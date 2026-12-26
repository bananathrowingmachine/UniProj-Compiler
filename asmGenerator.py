from classdefs import *

def baseType(t):
    while isinstance(t, VarType):
        t = t.type
    return t


def collectAccessEdges(expr, loopVars: set, edges: set):
    match expr:
        case ArrayExpr():
            collectAccessEdges(expr.var, loopVars, edges)
            names = [ix.token.text for ix in expr.list.vals
                     if isinstance(ix, VarExpr) and ix.token.text in loopVars]
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    if names[i] != names[j]:
                        edges.add((names[j], names[i]))
            for ix in expr.list.vals:
                collectAccessEdges(ix, loopVars, edges)
        case BinopExpr():
            collectAccessEdges(expr.left, loopVars, edges)
            collectAccessEdges(expr.right, loopVars, edges)
        case UnopExpr():
            collectAccessEdges(expr.expr, loopVars, edges)
        case _:
            pass

def tensorContraction(ASTList: list[ASTtype]) -> list[ASTtype]:
    for node in ASTList:
        outer = getattr(node, 'expr', None)   # FnCmd etc. have no .expr
        if not (isinstance(outer, ArrayLoopExpr) and isinstance(outer.expr, SumLoopExpr)):
            continue
        sumLoop = outer.expr
        victim = sumLoop.expr
        if not isinstance(victim, (VarExpr, IntExpr, FloatExpr, BinopExpr, UnopExpr, ArrayExpr)):
            continue
        if not isinstance(baseType(victim.type), (IntType, FloatType)):
            continue

        arrNames = [v.text for v in outer.vars]
        sumNames = [v.text for v in sumLoop.vars]

        edges = set()
        collectAccessEdges(victim, set(arrNames) | set(sumNames), edges)

        # Natural (unoptimized) nest is: array vars outermost, sum vars inside,
        # last variable of each list innermost. Listed here innermost-first.
        natural = list(reversed(sumNames)) + list(reversed(arrNames))
        remaining = list(natural)
        topOrder = []
        while remaining:
            for n in remaining:  # remaining stays in natural order
                if not any(b == n and a in remaining for (a, b) in edges):
                    topOrder.append(n)
                    remaining.remove(n)
                    break
            else:
                return None
        if topOrder is None:
            continue   # contradictory access patterns, leave the loop unoptimized

        node.expr = TensorContractionExpr(vars=outer.vars, exprs=outer.exprs, expr=outer.expr,
                                          token=outer.token, type=outer.type, topSorted=topOrder,
                                          edges=edges)
    return ASTList

class asmGenerator:
    def __init__(self, optimize):
        self.jumps = 1
        self.dataLines = ["section .data"]
        self.rsp = 0
        self.mainFnLines = self.fnPrelude(None)
        self.constDict = {}
        self.functionLines = []
        self.globalMap = {}
        self.mapVars = {'argnum' : -16, 'args' : -16}
        self.funcVars = {}
        self.localsSize = 0
        self.globalScope = 0
        self.optimize = optimize

    @classmethod
    def toASM(cls, nodes: list[ASTtype], optimize):
        if optimize == 3:
            nodes = tensorContraction(nodes)
        asmGenCls = asmGenerator(optimize)
        for node in nodes:
            match node:
                case ShowCmd():
                    lines = asmGenCls.convertShowCmd(node)
                    asmGenCls.mainFnLines.extend(lines)
                case FnCmd():
                    asmGenCls.globalScope += 1
                    temp = asmGenCls.rsp
                    asmGenCls.rsp = 0

                    lines = asmGenCls.fnPrelude(node)
                    lines.extend(asmGenCls.convertFn(node))

                    asmGenCls.rsp += 8
                    asmGenCls.functionLines.extend(lines)
                    asmGenCls.rsp = temp
                    asmGenCls.globalScope -= 1
                case LetCmd():
                    lines = asmGenCls.convertLet(node)
                    asmGenCls.mainFnLines.extend(lines)
                    asmGenCls.localsSize += asmGenCls.sizeOf(node.expr.type)

        asmGenCls.mainFnLines.extend(asmGenCls.fnEpilogue())
        return asmGenCls.dataLines, asmGenCls.functionLines, asmGenCls.mainFnLines

    def convertShowCmd(self, node: ShowCmd) -> list[str]:
        lines = []
        lines, remove = self.addAlignment(lines, argSize=self.sizeOfArgs([node.expr]))
        lines.extend(self.convertExpr(node.expr))
        lines.extend([f"lea rdi, [rel const{self.getConstCount(str(node.expr.type))}]", "lea rsi, [rsp]", "call _show"])

        size = self.sizeOf(node.expr.type)
        lines.append(f"add rsp, {size}")
        self.rsp += size
        lines = self.rmvAlignment(lines, remove)

        return lines

    def convertFn(self, node: FnCmd):
        import copy
        self.globalMap = copy.copy(self.mapVars)

        isArrRet = isinstance(node.type, ArrayType)
        localsSize = 8 if isArrRet else 0          # saved rdi
        stackOff = 16                              # first stack-passed arg is at rbp + 16
        regIdx = 2 if isArrRet else 1              # rbp-8 holds saved rdi for array returns
        for i, arg in enumerate(node.args):
            if isinstance(arg.type, ArrayType):
                base = stackOff
                self.mapVars[arg.var.var.text] = f"-{base}"
                for j, inxVar in enumerate(getattr(arg.var, "arr", [])):
                    self.mapVars[inxVar.text] = f"-{base + 8 * j}"
                stackOff += self.sizeOf(arg.type)
            elif i >= 6 and not isinstance(arg.type, FloatType):
                self.mapVars[arg.var.var.text] = f"-{stackOff}"   # overflow int, stays on caller's stack
                stackOff += 8
            else:
                self.mapVars[arg.var.var.text] = f"{regIdx * 8}"  # pushed in the prelude
                regIdx += 1
                localsSize += 8

        lines = []
        returned = False
        for stmt in node.body:
            match stmt:
                case LetStmt():
                    lines.extend(self.convertLet(stmt))
                    localsSize += self.sizeOf(stmt.expr.type)
                case ReturnStmt():
                    if isinstance(stmt.expr.type, ArrayType):
                        localsSize += self.sizeOf(stmt.expr.type)   # temp stays on the stack until the epilogue
                    lines.extend(self.convertRet(stmt, node.type, localsSize))
                    returned = True

        if not returned:
            lines.extend([f"mov rax, [rel const{self.getConstCount("1")}]", "push rax", "pop rax", 
                          f"add rsp, {localsSize}", "pop rbp", "ret\n"])
            # FN ret stack pointer ops are taken care of outside this function
        
        lines.append(f"") # need newline only after last ret
        self.rsp += localsSize
        self.mapVars = copy.copy(self.globalMap)
        return lines

    def convertLet(self, node: ASTtype):
        lines = self.convertExpr(node.expr)
        base = (self.rsp + 8) * -1
        map = self.mapVars
        map[node.var_name.var.text] = base

        if isinstance(node.var_name, LValueVar):
            return lines
        for i, var in enumerate(node.var_name.arr):
            map[var.text] = base - 8 * i
        return lines

    def convertRet(self, stmt: ReturnStmt, retType: Type, localsSize: int):
        lines = self.convertExpr(stmt.expr)
        if isinstance(retType, ArrayType):
            size = self.sizeOf(retType)
            lines.append("mov rax, [rbp - 8]")
            for off in reversed(range(0, size, 8)):
                lines.extend([f"mov r10, [rsp + {off}]", f"mov [rax + {off}], r10"])
            # value stays on the stack; convertFn frees it via localsSize
        elif isinstance(retType, FloatType):
            lines.extend(["movsd xmm0, [rsp]", "add rsp, 8"])
            self.rsp += 8
        else:
            lines.append("pop rax")
            self.rsp += 8
                
        lines.append(f"add rsp, {localsSize}")
        lines.extend(["pop rbp", "ret"])
        return lines

    def convertExpr(self, node: ASTtype):
        match node:
            case IntExpr():
                if self.optimize >= 1 and -2147483649 < int(node.token.text) < 2147483648:
                    lines = [f"push qword {node.token.text}"]
                else:
                    lines = [f"mov rax, [rel const{self.getConstCount(node.token.text)}]", "push rax"]
                self.rsp -= 8
            case FloatExpr():
                lines = [f"mov rax, [rel const{self.getConstCount(node.token.text)}]", "push rax"]   
                self.rsp -= 8 
            case TrueExpr():
                if self.optimize >= 1:
                    lines = ["push qword 1"]
                else:
                    lines = [f"mov rax, [rel const{self.getConstCount("1")}]", "push rax"]
                self.rsp -= 8
            case FalseExpr():
                if self.optimize >= 1:
                    lines = ["push qword 0"]
                else:
                    lines = [f"mov rax, [rel const{self.getConstCount("0")}]", "push rax"]
                self.rsp -= 8
            case VarExpr():
                offset, refReg = self.getOffset(node.token.text)
                size = self.sizeOf(node.type)
                lines = [f"sub rsp, {size}"]
                self.rsp -= size
                while size > 0:
                    size -= 8
                    lines.append(f"mov r10, [{refReg} - {offset} + {size}]")
                    lines.append(f"mov [rsp + {size}], r10")
            case BinopExpr():
                if node.token.text == '%' and isinstance(node.left.type, FloatType):
                    return self.convertFloatMod(node)
                if self.optimize >=1 and node.token.text == '*' and (isinstance(node.left, IntExpr) or isinstance(node.right, IntExpr)):
                    return self.convertIntMult(node)                    
                
                lines = self.convertExpr(node.right)
                lines.extend(self.convertExpr(node.left))
                if isinstance(node.left.type, FloatType):
                    self.convertFloatBinop(node, lines)
                else:
                    self.convertIntBinop(node, lines)
            case UnopExpr():
                lines = self.convertExpr(node.expr)
                if isinstance(node.expr.type, (IntType, BoolType)):
                    lines.extend(["pop rax", "neg rax" if node.token.text == "-" else "xor rax, 1", "push rax"])
                elif isinstance(node.expr.type, FloatType):
                    lines.extend(["movsd xmm1, [rsp]", "add rsp, 8", "pxor xmm0, xmm0", "subsd xmm0, xmm1", "sub rsp, 8", "movsd [rsp], xmm0"])
            case Exprs():
                lines = self.convertExprs(node)
            case VarParenExpr():
                lines = self.convertVarParenExpr(node)
            case SumLoopExpr():
                lines = self.convertLoopExpr(node, False)
            case ArrayLoopExpr():
                lines = self.convertLoopExpr(node, True)
            case TensorContractionExpr():
                lines = self.convertTensorExpr(node)
            case ArrayExpr():
                lines = self.convertArrayExpr(node)
            case IfExpr():
                lines = self.convertIfExpr(node)

        return lines

    def convertIntMult(self, node: BinopExpr):
        import math
        lines = []
        leftlines = []
        rightlines = []
        lnum = int(node.left.token.text) if isinstance(node.left, IntExpr) else -1
        lIsPow = True
        if not ((lnum & (lnum-1)) == 0 and lnum > 0):
            leftlines = (self.convertExpr(node.left))
            lines.extend(leftlines)
            lIsPow = False
        
        rnum = int(node.right.token.text) if isinstance(node.right, IntExpr) else -1
        rIsPow = True
        if not ((rnum & (rnum-1)) == 0 and rnum > 0) or lIsPow:
            rightlines = (self.convertExpr(node.right))
            lines.extend(rightlines)
            rIsPow = False

        num = lnum if lIsPow else rnum
        log2Num = int(math.log2(num)) if num > 0 else 0
        if (lIsPow or rIsPow) and log2Num > 0:
            lines.extend(["pop rax", f"shl rax, {log2Num}", "push rax"])
        elif (not lIsPow) and (not rIsPow):
            lines = rightlines
            lines.extend(leftlines)
            lines.extend(["pop rax", "pop r10", "imul rax, r10", "push rax"])
            self.rsp += 8
        return lines

    def convertArrayExpr(self, node: ArrayExpr):
        argCount = len(node.list.vals)
        isLocalOpt = self.optimize >= 1 and isinstance(node.var, VarExpr)
        lines = []
        if not isLocalOpt:
            lines = self.convertExpr(node.var)

        for expr in reversed(node.list.vals):
            lines.extend(self.convertExpr(expr))

        gap = self.optimOffset(node, argCount)
        for idx in range(argCount):
            lines.extend([
                f"mov rax, [rsp + {idx * 8}]",
                "cmp rax, 0",
                f"jge .jump{self.jumps}",
            ])
            lines, remove = self.addAlignment(lines, len(lines))
            lines.extend([
                f"lea rdi, [rel const{self.getConstCount('negative array index')}]",
                "call _fail_assertion",
            ])
            lines = self.rmvAlignment(lines, remove)
            lines.extend([f".jump{self.jumps}:"])
            self.jumps += 1

            lines.extend([f"cmp rax, [rsp + {idx * 8 + gap}]", f"jl .jump{self.jumps}"])
            lines, remove = self.addAlignment(lines, len(lines))
            lines.extend([
                f"lea rdi, [rel const{self.getConstCount('index too large')}]",
                "call _fail_assertion",
            ])
            lines = self.rmvAlignment(lines, remove)
            lines.extend([f".jump{self.jumps}:"])
            self.jumps += 1

        lines.append(f"mov rax, [rsp + 0]") if self.optimize >= 1 else lines.append("mov rax, 0")
        start = 1 if self.optimize >= 1 else 0
        for idx in range(start, argCount):
            offset = idx * 8 + gap
            lines.extend([
                f"imul rax, [rsp + {offset}]",
                f"add rax, [rsp + {idx * 8}]",
            ])

        elementS = self.sizeOf(node.var.type.type)
        lines.extend([
            self.multOrShift("rax", elementS, f"{elementS}"),
            f"add rax, [rsp + {gap + argCount * 8}]",
        ])

        if self.optimize >= 1:
            lines.extend([f"add rsp, {argCount * 8}"])
        else:
            lines.extend(["add rsp, 8"] * argCount)
        self.rsp += 8 * argCount

        if not isLocalOpt:
            arrSize = self.sizeOf(node.var.type)
            lines.append(f"add rsp, {arrSize}")
            self.rsp += arrSize

        lines.append(f"sub rsp, {elementS}")
        self.rsp -= elementS

        while elementS > 0:
            lines.extend([
                f"mov r10, [rax + {elementS - 8}]",
                f"mov [rsp + {elementS - 8}], r10",
            ])
            elementS -= 8

        return lines

    # Calculates gap between rsp and the array (returns beginning of indices)
    def optimOffset(self, node: ArrayExpr, argCount: int):
        base_gap = (argCount) * 8
        if self.optimize >= 1 and isinstance(node.var, VarExpr):
            offset, ref_reg = self.getOffset(node.var.token.text)
            if ref_reg == "rbp":
                return (-self.rsp - int(offset)) - 8 # 8 accounts for fact that rbp = -8
        return base_gap # unoptimized gap, it assumes there are index variables on the stack (to perform indexing)

    def convertTensorExpr(self, node):
        import copy
        nA = len(node.vars)            # array-loop variables
        nS = len(node.expr.vars)       # sum-loop variables
        nV = nA + nS
        savedMap = copy.copy(self.mapVars)

        lines = ["sub rsp, 8"]
        self.rsp -= 8

        for idx in reversed(range(nA)):
            lines.extend(self.convertExpr(node.exprs[idx]))
            lines.extend(["mov rax, [rsp]", "cmp rax, 0", f"jg .jump{self.jumps}"])
            lines, remove = self.addAlignment(lines, idx=len(lines))
            lines.extend([f"lea rdi, [rel const{self.getConstCount('non-positive loop bound')}]", "call _fail_assertion"])
            lines = self.rmvAlignment(lines, remove)
            lines.append(f".jump{self.jumps}:")
            self.jumps += 1

        for idx in reversed(range(nS)):
            lines.extend(self.convertExpr(node.expr.exprs[idx]))
            lines.extend(["mov rax, [rsp]", "cmp rax, 0", f"jg .jump{self.jumps}"])
            lines, remove = self.addAlignment(lines, idx=len(lines))
            lines.extend([f"lea rdi, [rel const{self.getConstCount('non-positive loop bound')}]", "call _fail_assertion"])
            lines = self.rmvAlignment(lines, remove)
            lines.append(f".jump{self.jumps}:")
            self.jumps += 1

        size = self.sizeOf(node.type.type)
        lines.append(f"mov rdi, {size}")
        for idx in range(nA):
            lines.extend([f"imul rdi, [rsp + {nS * 8} + {8 * idx}]", f"jno .jump{self.jumps}"])
            lines, remove = self.addAlignment(lines, idx=len(lines))
            lines.extend([f"lea rdi, [rel const{self.getConstCount('overflow computing array size')}]",
                          "call _fail_assertion"])
            lines = self.rmvAlignment(lines, remove)
            lines.append(f".jump{self.jumps}:")
            self.jumps += 1

        lines, remove = self.addAlignment(lines, idx=len(lines))
        lines.append("call _jpl_alloc")
        lines = self.rmvAlignment(lines, remove)
        lines.append(f"mov [rsp + {nV * 8}], rax")

        for var in reversed(node.vars):
            lines.extend(["mov rax, 0", "push rax"])
            self.rsp -= 8
            self.mapVars[var.text] = (self.rsp + 8) * -1

        for var in reversed(node.expr.vars):
            lines.extend(["mov rax, 0", "push rax"])
            self.rsp -= 8
            self.mapVars[var.text] = (self.rsp + 8) * -1

        loopJump = self.jumps
        self.jumps += 1
        lines.append(f".jump{loopJump}:")

        lines.extend(self.convertExpr(node.expr.expr))   # body value is now at [rsp]

        optim = self.optimize >= 1
        arrVarOff = 8 + nS * 8                 # array var 0
        arrBoundOff = 8 + nV * 8 + nS * 8      # bound of array var 0
        if optim:
            lines.append(f"mov rax, [rsp + {arrVarOff}]")
            start = 1
        else:
            lines.append("mov rax, 0")
            start = 0
        for idx in range(start, nA):
            bound = node.exprs[idx]
            if optim and isinstance(bound, IntExpr):
                lines.append(self.multOrShift("rax", int(bound.token.text), "", True))
            else:
                lines.append(f"imul rax, [rsp + {arrBoundOff + idx * 8}]")
            lines.append(f"add rax, [rsp + {arrVarOff + idx * 8}]")

        lines.extend([self.multOrShift("rax", size, f"{size}"), f"add rax, [rsp + {8 + nV * 16}]"])

        if isinstance(self.baseType(node.expr.type), FloatType):
            lines.extend(["movsd xmm0, [rsp]", "add rsp, 8", "addsd xmm0, [rax]", "movsd [rax], xmm0"])
        else:
            lines.extend(["pop r10", "add [rax], r10"])
        self.rsp += 8

        sumNames = [v.text for v in node.expr.vars]
        arrNames = [v.text for v in node.vars]
        for n in node.topSorted:
            if n in sumNames:
                offset = sumNames.index(n) * 8
            else:
                offset = nS * 8 + arrNames.index(n) * 8
            boundOffset = offset + nV * 8
            lines.extend([f"add qword [rsp + {offset}], 1", f"mov rax, [rsp + {offset}]",
                          f"cmp rax, [rsp + {boundOffset}]", f"jl .jump{loopJump}",
                          f"mov qword [rsp + {offset}], 0"])

        lines.pop()
        lines.extend([f"add rsp, {nV * 8}", f"add rsp, {nS * 8}"])
        self.rsp += nV * 8 + nS * 8
        self.mapVars = savedMap

        return lines

    def convertLoopExpr(self, node: Expr, loopType: bool):
        import copy
        lines = ["sub rsp, 8"]
        self.rsp -= 8

        temp = copy.copy(self.mapVars)
        for idx in reversed(range(len(node.vars))):                    
            lines.extend(self.convertExpr(node.exprs[idx]))
            lines.extend(["mov rax, [rsp]", "cmp rax, 0", f"jg .jump{self.jumps}"])
            lines, remove = self.addAlignment(lines, idx=len(lines))
            lines.extend([f"lea rdi, [rel const{self.getConstCount('non-positive loop bound')}]", "call _fail_assertion"])
            lines = self.rmvAlignment(lines, remove)
            lines.append(f".jump{self.jumps}:")
            self.jumps += 1

        if loopType:
            loopJump = self.convertArrayLoopExpr(node, lines, self.mapVars)
        else:
            loopJump = self.convertSumLoopExpr(node, lines, self.mapVars)

        offset = len(node.vars) * 8 - 8
        boundOffset = len(node.vars) * 16 - 8
        for _ in reversed(node.vars):
            lines.extend([f"add qword [rsp + {offset}], 1", f"mov rax, [rsp + {offset}]", f"cmp rax, [rsp + {boundOffset}]", 
                        f"jl .jump{loopJump}", f"mov qword [rsp + {offset}], 0"])
            offset -= 8
            boundOffset -= 8
        lines.pop()
        lines.extend([f"add rsp, {len(node.vars) * 8}"] * (1 if loopType else 2))
        self.rsp += (len(node.vars) * 8) * (1 if loopType else 2)

        self.mapVars = temp

        return lines

    def convertArrayLoopExpr(self, node: Expr, lines: list[str], map):
        size = self.sizeOf(node.type.type)
        lines.append(f"mov rdi, {size}") 
        for idx in range(len(node.vars)): 
            lines.extend([f"imul rdi, [rsp + 0 + {8 * idx}]", f"jno .jump{self.jumps}"])
            lines, remove = self.addAlignment(lines, idx=len(lines))
            lines.extend([f"lea rdi, [rel const{self.getConstCount('overflow computing array size')}]",
                       "call _fail_assertion"])
            lines = self.rmvAlignment(lines, remove)
            lines.append(f".jump{self.jumps}:")
            self.jumps += 1

        lines, remove = self.addAlignment(lines, idx=len(lines))
        lines.append("call _jpl_alloc")
        lines = self.rmvAlignment(lines, remove)
        lines.append(f"mov [rsp + {len(node.vars) * 8}], rax")
        for var in reversed(node.vars):
            lines.extend(["mov rax, 0", "push rax"])
            self.rsp -= 8
            self.mapVars[var.text] = (self.rsp + 8) * -1

        loopJump = self.jumps
        self.jumps += 1

        lines.append(f".jump{loopJump}:")
        lines.extend(self.convertExpr(node.expr))

        optim = self.optimize >= 1
        if optim:
            lines.append(f"mov rax, [rsp + {(int(size/8)) * 8}]")
            start = 1
        else:
            lines.append(f"mov rax, 0")
            start = 0
        for idx in range(start, len(node.vars)):
            isnum = isinstance(node.exprs[idx], IntExpr)
            offset = int(node.exprs[idx].token.text) if (optim and isnum) else (idx + len(node.vars) + int(size/8)) * 8
            lines.extend([self.multOrShift("rax", offset, f"[rsp + {offset}]", optim) if isnum else f"imul rax, [rsp + {offset}]", 
                          f"add rax, [rsp + {(idx + int(size/8)) * 8}]"])
        
        lines.extend([self.multOrShift("rax", size, f"{size}"), f"add rax, [rsp + {len(node.vars) * 16 + size}]"])
        
        for idx in range(size - 8, -1, -8):
            lines.extend([f"mov r10, [rsp + {idx}]", f"mov [rax + {idx}], r10"])
        lines.append(f"add rsp, {size}")
        self.rsp += size
        return loopJump

    def multOrShift(self, reg: str, num: int, alt: str, mulWNum = False):
        import math

        if self.optimize >= 1 and (num & (num-1)) == 0 and num > 0:
            return f"shl {reg}, {int(math.log2(num))}"
        if mulWNum:
            return f"imul {reg}, {num}"
        return f"imul {reg}, {alt}"

    def convertSumLoopExpr(self, node: Expr, lines: list[str], map):
        lines.extend(["mov rax, 0", f"mov [rsp + {len(node.vars) * 8}], rax"])
        for var in reversed(node.vars):
            lines.extend(["mov rax, 0", "push rax"])
            self.rsp -= 8
            self.mapVars[var.text] = (self.rsp + 8) * -1

        loopJump = self.jumps
        self.jumps += 1

        lines.extend([f".jump{loopJump}:"])
        lines.extend(self.convertExpr(node.expr))
        if isinstance(node.expr.type, FloatType):
            lines.extend(["movsd xmm0, [rsp]", "add rsp, 8", f"addsd xmm0, [rsp + {len(node.vars) * 16}]", f"movsd [rsp + {len(node.vars) * 16}], xmm0"])
            self.rsp += 8
        else:
            lines.extend(["pop rax", f"add [rsp + {len(node.vars) * 16}], rax"])
            self.rsp += 8

        return loopJump

    def convertIfExpr(self, node: Expr):
        lines = self.convertExpr(node.condExpr)

        if self.optimize >= 1 and node.thenExpr.token.text == '1' and node.elseExpr.token.text == '0':
            return lines

        elseJump = self.jumps
        self.jumps += 1
        thenJump = self.jumps
        self.jumps += 1
        lines.extend(["pop rax", "cmp rax, 0", f"je .jump{elseJump}"])
        self.rsp += 8

        lines.extend(self.convertExpr(node.thenExpr))
        lines.extend([f"jmp .jump{thenJump}", f".jump{elseJump}:"])
        self.rsp += self.sizeOf(node.type)
        lines.extend(self.convertExpr(node.elseExpr))

        lines.append(f".jump{thenJump}:")
        return lines

    def convertVarParenExpr(self, node: Expr):
        lines = []
        args = node.list.vals
        is_array_ret = isinstance(node.type, ArrayType)
        if is_array_ret:
            retSize = self.sizeOf(node.type)
            lines.append(f"sub rsp, {retSize}")
            self.rsp -= retSize

        lines, remove = self.addAlignment(lines, idx=len(lines), argSize=self.sizeOfArgs(args, builtinFn=False))
        def onStack(i):
            t = args[i].type
            return isinstance(t, ArrayType) or (i >= 6 and not isinstance(t, FloatType))
        stackIdx = [i for i in range(len(args)) if onStack(i)]
        regIdx = [i for i in range(len(args)) if not onStack(i)]

        for i in reversed(stackIdx):
            lines.extend(self.convertExpr(args[i]))
        for i in reversed(regIdx):
            lines.extend(self.convertExpr(args[i]))

        argRegisters = ["rsi", "rdx", "rcx", "r8", "r9", "r10"] if is_array_ret else ["rdi", "rsi", "rdx", "rcx", "r8", "r9"]
        fcount = 0
        rcount = 0
        for i in regIdx:
            if isinstance(args[i].type, FloatType):
                lines.extend([f"movsd xmm{fcount}, [rsp]", "add rsp, 8"])
                self.rsp += 8
                fcount += 1
            else:
                lines.append(f"pop {argRegisters[rcount]}")
                self.rsp += 8
                rcount += 1

        stackArgs = [self.sizeOf(args[i].type) if isinstance(args[i].type, ArrayType) else 8 for i in stackIdx]

        if is_array_ret:
            offset = (8 if remove else 0) + sum(stackArgs)
            lines.append(f"lea rdi, [rsp + {offset}]")

        lines.append(f"call _{node.var.text}")
        for size in stackArgs:
            lines.append(f"add rsp, {size}")
            self.rsp += size
        lines = self.rmvAlignment(lines, remove)

        if is_array_ret:
            pass
        elif isinstance(node.type, FloatType):
            lines.extend(["sub rsp, 8", "movsd [rsp], xmm0"])
            self.rsp -= 8
        else:
            lines.append("push rax")
            self.rsp -= 8
        return lines

    def convertExprs(self, node : Exprs):
        lines = []
        for expr in reversed(node.vals):
            lines.extend(self.convertExpr(expr))

        size = self.sizeOf(node.vals[0].type)
        # allocation
        lines.append(f"mov rdi, {len(node.vals)*size}")
        lines, remove = self.addAlignment(lines, idx=len(lines))
        lines.append("call _jpl_alloc")
        lines = self.rmvAlignment(lines, remove)
        # moving stuff
        for idx in reversed(range(0, len(node.vals)*size, 8)):
            lines.extend([f"mov r10, [rsp + {idx}]", f"mov [rax + {idx}], r10"])
        lines.extend([f"add rsp, {len(node.vals)*size}", "push rax", f"mov rax, {len(node.vals)}", "push rax"])
        self.rsp += len(node.vals)*size
        self.rsp -= 16

        return lines

    def convertIntBinop(self, node: BinopExpr, lines: list[str]) -> list[str]:
        lines.extend(["pop rax", "pop r10"])
        self.rsp += 16
        match node.token.text:
            case '+':
                lines.extend(["add rax, r10", "push rax"])
            case '-':
                lines.extend(["sub rax, r10", "push rax"])
            case '*':
                lines.extend(["imul rax, r10", "push rax"])
            case '/':
                lines.extend(["cmp r10, 0", f"jne .jump{self.jumps}"]) 
                lines, didSomething = self.addAlignment(lines, idx=len(lines))
                lines.extend([f"lea rdi, [rel const{self.getConstCount("divide by zero")}]", "call _fail_assertion"])
                lines = self.rmvAlignment(lines, didSomething)
                lines.extend([f".jump{self.jumps}:"])
                self.jumps += 1
                lines.extend(["cqo", "idiv r10", "push rax"])
            case '%':
                lines.extend(["cmp r10, 0", f"jne .jump{self.jumps}"])
                lines, remove = self.addAlignment(lines, idx=len(lines))
                lines.extend([f"lea rdi, [rel const{self.getConstCount("mod by zero")}]", "call _fail_assertion"])
                lines = self.rmvAlignment(lines, remove)
                lines.extend([f".jump{self.jumps}:", "cqo", "idiv r10", "mov rax, rdx", "push rax"])
                self.jumps += 1
            case '<':
                lines.extend(["cmp rax, r10", "setl al", "and rax, 1", "push rax"])
            case '>':
                lines.extend(["cmp rax, r10", "setg al", "and rax, 1", "push rax"])
            case '==':
                lines.extend(["cmp rax, r10", "sete al", "and rax, 1", "push rax"])
            case '!=':
                lines.extend(["cmp rax, r10", "setne al", "and rax, 1", "push rax"])
            case '<=':
                lines.extend(["cmp rax, r10", "setle al", "and rax, 1", "push rax"])
            case '>=':
                lines.extend(["cmp rax, r10", "setge al", "and rax, 1", "push rax"])
        self.rsp -= 8

    def convertFloatMod(self, node: BinopExpr):
        lines = []
        lines, remove = self.addAlignment(lines)

        lines.extend(self.convertExpr(node.right))
        lines.extend(self.convertExpr(node.left))

        lines.extend(["movsd xmm0, [rsp]", "add rsp, 8", "movsd xmm1, [rsp]", "add rsp, 8"])
        self.rsp += 16
        lines.append("call _fmod")
        lines = self.rmvAlignment(lines, remove)
        lines.extend(["sub rsp, 8", "movsd [rsp], xmm0"])
        self.rsp -= 8
        
        return lines

    def convertFloatBinop(self, node: BinopExpr, lines: list[str]):
        lines.extend(["movsd xmm0, [rsp]", "add rsp, 8", "movsd xmm1, [rsp]", "add rsp, 8"])
        self.rsp += 16
        match node.token.text:
            case '+':
                lines.extend(["addsd xmm0, xmm1", "sub rsp, 8", "movsd [rsp], xmm0"])
            case '-':
                lines.extend(["subsd xmm0, xmm1", "sub rsp, 8", "movsd [rsp], xmm0"])
            case '*':
                lines.extend(["mulsd xmm0, xmm1", "sub rsp, 8", "movsd [rsp], xmm0"])
            case '/':
                lines.extend(["divsd xmm0, xmm1", "sub rsp, 8", "movsd [rsp], xmm0"])
            case '%':
                lines, remove = self.addAlignment(lines)#self.align(lines, FloatType())
                lines.extend(["call _fmod"])
                lines = self.rmvAlignment(lines, remove)
                lines.extend(["sub rsp, 8", "movsd [rsp], xmm0"])
            case '<':
                lines.extend(["cmpltsd xmm0, xmm1", "movq rax, xmm0", "and rax, 1", "push rax"])
            case '>':
                lines.extend(["cmpltsd xmm1, xmm0", "movq rax, xmm1", "and rax, 1", "push rax"])
            case '==':
                lines.extend(["cmpeqsd xmm0, xmm1", "movq rax, xmm0", "and rax, 1", "push rax"])
            case '!=':
                lines.extend(["cmpneqsd xmm0, xmm1", "movq rax, xmm0", "and rax, 1", "push rax"])
            case '<=':
                lines.extend(["cmplesd xmm0, xmm1", "movq rax, xmm0", "and rax, 1", "push rax"])
            case '>=':
                lines.extend(["cmplesd xmm1, xmm0", "movq rax, xmm1", "and rax, 1", "push rax"])
        
        self.rsp -= 8
        return lines

    def addAlignment(self, lines: list[str], idx = 0, argSize = 0):
        if (self.rsp + argSize - 8) % 16 != 0:
            lines.insert(idx, "sub rsp, 8")
            self.rsp -= 8
            return lines, True
        return lines, False

    def rmvAlignment(self, lines: list[str], remove: bool):
        if remove:
            self.rsp += 8
            lines.append("add rsp, 8")
        return lines

    def getConstCount(self, input: str):
        if input in self.constDict.keys():
            return self.constDict[input]
        try:
            float(input)
            isNum = True
        except ValueError:
            isNum = False
        if isNum:
            self.dataLines.append(f"const{len(self.constDict)}: dq {input}")
        else:
            self.dataLines.append(f"const{len(self.constDict)}: db `{input}`, 0")
        self.constDict[input] = len(self.constDict)
        return len(self.constDict) - 1

    def sizeOf(self, type: ASTtype):
        type = self.baseType(type)
        match type:
            case ArrayType():
                return 8 * (type.dims + 1)
            case _:
                return 8

    def sizeOfArgs(self, argList: list[Expr], builtinFn = True):
        total = 0
        for idx, arg in enumerate(argList):
            t = self.baseType(arg.type)
            if builtinFn:
                total += self.sizeOf(t)
            elif isinstance(t, ArrayType) or (idx >= 6 and not isinstance(t, FloatType)):
                total += self.sizeOf(t)
        return total

    def baseType(self, type: ASTtype):
        match type:
            case VarType():
                return self.baseType(type.type)
            case _:
                return type

    def getOffset(self, varName: str):
        if self.globalMap.__contains__(varName):
            if self.globalScope == 0:
                return self.globalMap[varName], "rbp"
            return self.globalMap[varName], "r12"
        return self.mapVars[varName], "rbp"

    def fnPrelude(self, node: FnCmd):
        funcName = node.name.text if node is not None else "jpl_main"
        prelude = [f"{funcName}:", f"_{funcName}:", "push rbp", "mov rbp, rsp"]
        if node is None:
            prelude.extend(["push r12", f"mov r12, rbp"])
            self.rsp -= 16
        else:
            self.rsp -= 8                      # push rbp
            isArrRet = isinstance(node.type, ArrayType)
            if isArrRet:
                prelude.append("push rdi")
                self.rsp -= 8
            fcount = 0
            rcount = 0
            argRegisters = ["rsi", "rdx", "rcx", "r8", "r9", "r10"] if isArrRet else ["rdi", "rsi", "rdx", "rcx", "r8", "r9"]
            for i in range(min(6, len(node.args))):
                if isinstance(node.args[i].type, FloatType):
                    prelude.extend(["sub rsp, 8", f"movsd [rsp], xmm{fcount}"])
                    fcount += 1
                    self.rsp -= 8
                elif not isinstance(node.args[i].type, ArrayType):
                    prelude.append(f"push {argRegisters[rcount]}")
                    rcount += 1
                    self.rsp -= 8
            for i in range(6, len(node.args)):
                if isinstance(node.args[i].type, FloatType):
                    prelude.extend(["sub rsp, 8", f"movsd [rsp], xmm{fcount}"])
                    fcount += 1
                    self.rsp -= 8
        return prelude

    # Only being called in main right now
    def fnEpilogue(self):
        if self.localsSize > 0:
            post = [f"add rsp, {self.localsSize}"]
            self.rsp += self.localsSize
        else:
            post = []
        post.extend(["pop r12", "pop rbp", "ret\n"])
        self.rsp += 16
        
        return post
