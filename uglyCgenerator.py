from classdefs import *

class uglyCgenerator:
    def __init__(self, env):
        self.jumps = 1
        self.builtinStruct = {"_a1_int64_t", "_a2_rgba"}
        self.structList: list[list] = []
        self.env = env

    @classmethod
    def toUglyC(cls, nodes: list[ASTtype], env):
        count = 0
        mapVars: dict[str, str] = {"args": "args", "argnum": "args.d0",}
        fnList = [[]]
        mainFnLines = ["void jpl_main(_a1_int64_t args) {"]
        uglyCgenCls = cls(env)
        for node in nodes:
            main, func, struct, count = uglyCgenCls.matchCmd(node, count, mapVars)
            if main is not None:
                mainFnLines.extend(main)
            if func is not None:
                fnList.append(func)
            if struct is not None:
                uglyCgenCls.structList.append(struct)
        mainFnLines.append("}\n")
        fnList.append(mainFnLines)

        uglyCgenCls.sortStructs()
        return uglyCgenCls.structList, fnList

    def matchCmd(self, node: ASTtype, count: int, mapVars: dict[str, str]) -> tuple[list[str], int, Targets]:
        main = None
        func = None
        struct = None
        match node:
            case ShowCmd():
                main, count = self.convertShowCmd(node, count, mapVars)
                target = Targets.MAIN
            case PrintCmd():
                main = self.convertPrintCmd(node)
                target = Targets.MAIN
            case LetCmd():
                main, count = self.convertLetCmd(node, count, mapVars)
                target = Targets.MAIN
            case AssertCmd():
                main, count = self.convertAssertCmd(node, count, mapVars)
                target = Targets.MAIN
            case StructCmd():
                struct = self.convertStructCmd(node)
                target = Targets.STRUCT
            case FnCmd():
                func = self.convertFnCmd(node, 0, mapVars)
                target = Targets.FUNC
            case ReadCmd():
                main, count = self.convertReadCmd(node, count, mapVars)
                target = Targets.MAIN
            case WriteCmd():
                main, count = self.convertWriteCmd(node, count, mapVars)
                target = Targets.MAIN
            case TimeCmd():
                main, count, before = self.convertTimeCmdBefore(node, count, mapVars)
                m, f, s, count = self.convertTimeCmdCmd(node, count, mapVars)
                if m is not None:
                    main.extend(m)
                if f is not None:
                    func = f
                if s is not None:
                    struct = s
                m, count = self.convertTimeCmdAfter(count, before)
                main.extend(m)
                #lines, count, target = self.convertTimeCmd(node, count, mapVars)

        return main, func, struct, count

    def convertReadCmd(self, node: ASTtype, count: int, mapVars: dict[str, str]):
        lines = [f"_a2_rgba _{count} = read_image({node.file.text});"]
        mapVars[node.lvalue.var.text] = f"_{count}"
        if isinstance(node.lvalue, LValueArr):
            idx = 0
            for var in node.lvalue.arr:
                lines.append(f"int64_t {var.text} = _{count}.d{idx};")
                mapVars[var.text] = f"_{count}.d{idx}"
                idx += 1
        count += 1
        return lines, count

    def convertWriteCmd(self, node: ASTtype, count: int, mapVars: dict[str, str]):
        lines, count, resultVar = self.convertExpr(node.expr, [], count, mapVars)
        if isinstance(node.expr, VarExpr):
            resultVar = mapVars[node.expr.token.text]
        lines.append(f"write_image({resultVar}, {node.file.text});")

        return lines, count

    def convertTimeCmdBefore(self, node: ASTtype, count: int, mapVars: dict[str, str]):
        lines = []
        before = f"_{count}"
        count += 1
        lines.append(f"double {before} = get_time();")
        return lines, count, before

    def convertTimeCmdCmd(self, node: ASTtype, count: int, mapVars: dict[str, str]):
        main, func, struct, count = self.matchCmd(node.cmd, count, mapVars)
        return main, func, struct, count

    def convertTimeCmdAfter(self, count: int, before: str):
        after = f"_{count}"
        count += 1
        lines = [f"double {after} = get_time();", f"print_time({after} - {before});"]
        return lines, count
    
    def copyMapVars(self, mapVars: dict[str, str]):
        newMap = {}
        for k, v in mapVars.items():
            newMap[k] = k
        return newMap

    def convertFnCmd(self, node: ASTtype, count: int, mapVars):
        import copy
        oldMap = copy.copy(mapVars)
        mapVars = self.copyMapVars(mapVars)
        if len(node.args) == 0:
            body = [f"{self.toCType(node.type, True)} {node.name.text}() {{"]
        else:
            temp = [f"{self.toCType(bind.type, True)} {bind.var.var.text}," for bind in node.args]
            temp[0] = f"{self.toCType(node.type, True)} {node.name.text}({temp[0]}"
            temp[-1] = temp[-1][:-1] + ') {'
            body = [" ".join(temp)]

        for bind in node.args:
            varName = bind.var.var.text
            # argument names should map to their original names
            mapVars[varName] = varName
            if isinstance(bind.var, LValueArr):
                dim = 0
                # array lvalues should not map to their original names
                for var in bind.var.arr:
                    mapVars[var.text] = f"{varName}.d{dim}"
                    dim += 1

        returned = False
        for stmt in node.body:
            match stmt:
                case LetStmt():
                    lines, count = self.convertLetCmd(stmt, count, mapVars)
                    body.extend(lines)
                case AssertStmt():
                    lines, count = self.convertAssertCmd(stmt, count, mapVars)
                    body.extend(lines)
                case ReturnStmt():
                    returned = True
                    lines, count = self.convertRetStmt(stmt, count, mapVars)
                    body.extend(lines)
        
        if not returned:
            body.extend([f"void_t _{count} = {{}};", f"return _{count}"])
            count += 1
        body.append("}\n")

        mapVars = copy.copy(oldMap)
        return body

    def convertRetStmt(self, stmt: ASTtype, count: int, mapVars: dict[str, str]):
        if isinstance(stmt.expr, VarExpr):
            returnVar = mapVars[stmt.expr.token.text]
            lines = []
        else:
            lines, count, returnVar = self.convertExpr(stmt.expr, [], count, mapVars)

        if returnVar == "k":
            x = "helo"
        lines.append(f"return {returnVar};")

        return lines, count

    def convertShowCmd(self, node: ASTtype, count: int, mapVars: dict[str, str]):
        lines, count, var = self.convertExpr(node.expr, [], count, mapVars)
        if isinstance(node.expr, VarExpr) and node.expr.token.text in mapVars.keys():
            var = mapVars[node.expr.token.text]

        variableStr = self.structToTupleType(node.type)
        lines.append(f"show(\"{variableStr}\", &{var});")
        return lines, count

    def structToTupleType(self, myType: ASTtype) -> str:
        import re
        typeStr = str(myType)
        if isinstance(myType, VarType):
            typeStr = "(TupleType"
            structName = myType.typeName.text
            for _, type in self.env[structName].args:
                typeStr += f" {self.structToTupleType(type)}"
            typeStr += ")"
        elif hasattr(myType, 'type'):
            typeStr = re.sub(r'\(StructType [^)]*\)', self.structToTupleType(myType.type), typeStr)     

        return typeStr

    def convertPrintCmd(self, node: PrintCmd):
        return [f"print({node.message.text});"]

    def convertLetCmd(self, node: ASTtype, count: int, mapVars: dict[str, str]) -> int:
        lines, count, resultVar = self.convertExpr(node.expr, [], count, mapVars)
        mapVars[node.var_name.var.text] = resultVar
        
        if isinstance(node.var_name, LValueArr):
            idx = 0
            for var in node.var_name.arr:
                mapVars[var.text] = f"{resultVar}.d{idx}"
                idx += 1

        return lines, count

    def convertAssertCmd(self, node: ASTtype, count: int, mapVars: dict[str, str]) -> int:
        lines, count, resultVar = self.convertExpr(node.expr, [], count, mapVars)

        lines.append(f"if (0 != {resultVar})")
        lines.append(f"goto _jump{self.jumps};")
        lines.append(f"fail_assertion({node.message.text});")
        lines.append(f"_jump{self.jumps}:;")
        
        self.jumps += 1
        return lines, count

    def convertStructCmd(self, node: ASTtype):
        lines = ["typedef struct {"]
        for name, type in node.fields:
            if isinstance(type, ArrayType):
                typeName = self.arrayTypeToC(type, False)
            else:
                typeName = self.toCType(type, True) # TODO CHECK
            lines.append(f"{typeName} {name.text};")

        lines.append(f"}} {node.name.text};")
        return lines

    def createArrStruct(self, expr: ASTtype, structName: str, undirect: bool = True):
        lines = ["typedef struct {", "int64_t d0;"]
        if undirect:
            lines.extend([f"int64_t d{d};" for d in range(1, expr.type.dims)])
            lines.extend([f"{self.toCType(expr.type.type, True)} *data;", f"}} {structName};"])
        else:
            lines.extend([f"int64_t d{d};" for d in range(1, expr.dims)])
            lines.extend([f"{self.toCType(expr.type, True)} *data;", f"}} {structName};"])

        return lines

    def lastName(self, expr: Expr, count: int, mapVars: dict[str, str]) -> str:
        if isinstance(expr, VarExpr):
            return mapVars[expr.token.text]
        return f"_{count-1}"

    def getVarName(self, expr: Expr, lines: list[str], count: int, mapVars: dict[str, str]) -> tuple[list[str], int, str]:
        if isinstance(expr, VarExpr):
            if expr.token.text in mapVars.keys():
                return lines, count, mapVars[expr.token.text]
            else:
                return lines, count, expr.token.text
        return self.convertExpr(expr, lines, count, mapVars)

    def convertStructLiteralExpr(self, expr: Expr, lines: list[str], count: int, mapVars: dict[str, str]):
        variables = []
        for victim in expr.list:
            if isinstance(victim, IntExpr):
                lines.append(f"int64_t _{count} = {victim.intval};")
                variables.append(f"_{count}")
                count+=1
            elif isinstance(victim, FloatExpr):
                lines.append(f"double _{count} = {victim.intval}.0;")
                variables.append(f"_{count}")
                count+=1
            elif isinstance(victim, TrueExpr):
                lines.append(f"bool _{count} = true;")
                variables.append(f"_{count}")
                count+=1
            elif isinstance(victim, FalseExpr):
                lines.append(f"bool _{count} = false;")
                variables.append(f"_{count}")
                count+=1         
            elif isinstance(victim, VarExpr):
                variables.append(f"{mapVars[victim.token.text]}")
            else:
                lines, count, resultVar = self.convertExpr(victim, lines, count, mapVars)
                variables.append(resultVar)
        lines.append(f"{expr.token.text} _{count} = {{ {", ".join(variables)} }};")
        count+=1
        return count

    def convertVarParenExpr(self, expr: Expr, lines: list[str], count: int, mapVars: dict[str, str]):
        argNames = []
        for arg in expr.list.vals:
            lines, count, name = self.getVarName(arg, lines, count, mapVars)
            argNames.append(name)
        lines.append(f"{self.toCType(expr.type, True)} _{count} = {expr.var.text}({', '.join(argNames)});") # TODO CHECK
        count += 1
        return count

    def convertExpr(self, expr: ASTtype, lines: list[str],  count: int, mapVars: dict[str, str]):
        result = None
        match expr:
            case UnopExpr():
                lines, count, var = self.getVarName(expr.expr, lines, count, mapVars)
                lines.append(f"{self.toCType(expr.type)} _{count} = {expr.token.text}{var};")
                count += 1
            case BinopExpr():
                if expr.token.text in ["||", "&&"]:
                    count, result = self.convertAndOr(expr, lines, count, mapVars)
                else:
                    lines, count, lVar = self.getVarName(expr.left, lines, count, mapVars)
                    lines, count, rVar = self.getVarName(expr.right, lines, count, mapVars)

                    outType = self.toCType(expr.type, True) # TODO CHECK

                    if expr.token.text == "%" and isinstance(expr.type, FloatType):
                        lines.append(f"{outType} _{count} = fmod({lVar}, {rVar});")
                    else:
                        lines.append(f"{outType} _{count} = {lVar} {expr.token.text} {rVar};")
                    count += 1
            case DotExpr():
                if isinstance(expr.expr, StructLiteralExpr):
                    count = self.convertStructLiteralExpr(expr.expr, lines, count, mapVars)
                    jplExpr = f"_{count-1}.{expr.token.text}"
                elif isinstance(expr.expr, VarExpr):                  
                    jplExpr = f"{mapVars[expr.expr.token.text]}.{expr.token.text}"
                else:
                    lines, count, varName = self.convertExpr(expr.expr, lines, count, mapVars)
                    jplExpr = varName
                    jplExpr = f"{varName}.{expr.token.text}"
                if mapVars.get(jplExpr) == None:
                    lines.append(f"{self.toCType(expr.type, True)} _{count} = {jplExpr};") # TODO CHECK
                    #mapVars[expr.token.text] = jplExpr#f"_{count}"
                    count += 1
            case StructLiteralExpr():
                count = self.convertStructLiteralExpr(expr, lines, count, mapVars)
            case Exprs():
                count = self.convertExprs(expr, lines, count, mapVars)
            case ArrayExpr():
                count = self.convertArrayExpr(expr, lines, count, mapVars)
            case IfExpr():
                count, resultVar = self.convertIfExpr(expr, lines, count, mapVars)
                result = resultVar
            case VarParenExpr():
                count = self.convertVarParenExpr(expr, lines, count, mapVars)
            case SumLoopExpr():
                result = f"_{count}"
                count = self.convertSumLoop(expr, lines, count, mapVars)
            case ArrayLoopExpr():
                result = f"_{count}"
                count = self.convertArrayLoop(expr, lines, count, mapVars)
            case VarExpr():
                result = mapVars[expr.token.text]
            case IntExpr():
                lines.append(f"int64_t _{count} = {expr.intval};")
                count+=1
            case FloatExpr():
                lines.append(f"double _{count} = {expr.intval}.0;")
                count+=1
            case TrueExpr():
                lines.append(f"bool _{count} = true;")
                count+=1
            case FalseExpr():
                lines.append(f"bool _{count} = false;")
                count+=1
            case VoidExpr():
                lines.append(f"void_t _{count} = {{}};")
                count += 1
        if result is None:
            result = f"_{count-1}"
        return lines, count, result

    def convertArrayLoop(self, expr: ASTtype, lines: list[str], count: int, mapVars: dict[str, str]) -> int:
        lines.append(f"{self.toCType(expr.type, True)} _{count};")
        resultVar = f"_{count}"
        count += 1
        loopCondVars = []
        dim = 0
        for exp in expr.exprs:
            lines.append(f"// Computing bound for {expr.vars[dim].text}")
            lines, count, exprResultVar = self.convertExpr(exp, lines, count, mapVars)
            lines.extend([f"{resultVar}.d{dim} = {exprResultVar};", f"if ({exprResultVar} > 0)", f"goto _jump{self.jumps};", "fail_assertion(\"non-positive loop bound\");", f"_jump{self.jumps}:;"])
            loopCondVars.append(exprResultVar)
            self.jumps += 1
            dim += 1

        lines.extend(["// Computing total size of heap memory to allocate", f"int64_t _{count} = 1;"])
        memVar = f"_{count}"
        count += 1
        for var in loopCondVars:
            lines.append(f"{memVar} *= {var};")
        lines.extend([f"{memVar} *= sizeof({self.toCType(expr.type.type, True)});", f"{resultVar}.data = jpl_alloc({memVar});"])

        loopStateVars = []
        for idx in reversed(range(len(expr.vars))):
            mapVars[expr.vars[idx].text] = f"_{count}"
            lines.append(f"int64_t _{count} = 0; // {expr.vars[idx].text}")
            loopStateVars.append(f"_{count}")
            count += 1

        lines.append(f"_jump{self.jumps}:; // Begin body of loop")
        beginJump = self.jumps
        self.jumps += 1
        lines, count, bodyVar = self.convertExpr(expr.expr, lines, count, mapVars)

        lines.extend([f"int64_t _{count} = 0;"])
        dims = 0
        for var in reversed(loopStateVars):
            lines.extend([f"_{count} *= {resultVar}.d{dims};", f"_{count} += {var};"])
            dims += 1
        lines.append(f"{resultVar}.data[_{count}] = {bodyVar};")
        count += 1

        for loopState, loopCond in zip(loopStateVars, reversed(loopCondVars)):
            lines.extend([f"{loopState}++;", f"if ({loopState} < {loopCond})", f"goto _jump{beginJump};", f"{loopState} = 0;"])
        lines.pop()
        lines.append("// End body of loop")

        return count

    def convertSumLoop(self, expr: ASTtype, lines: list[str], count: int, mapVars: dict[str, str]) -> int:
        lines.append(f"{self.toCType(expr.type, True)} _{count};")
        resultVar = f"_{count}"
        count += 1
        loopCondVars = []
        idx = 0
        for exp in expr.exprs:
            lines.append(f"// Computing bound for {expr.vars[idx].text}")
            lines, count, exprResultVar = self.convertExpr(exp, lines, count, mapVars)
            lines.extend([f"if ({exprResultVar} > 0)", f"goto _jump{self.jumps};", "fail_assertion(\"non-positive loop bound\");", f"_jump{self.jumps}:;"])
            loopCondVars.append(exprResultVar)
            self.jumps += 1
            idx += 1

        lines.append(f"{resultVar} = 0;")
        loopStateVars = []
        for idx in reversed(range(len(expr.vars))):
            mapVars[expr.vars[idx].text] = f"_{count}"
            lines.append(f"int64_t _{count} = 0; // {expr.vars[idx].text}")
            loopStateVars.append(f"_{count}")
            count += 1

        lines.append(f"_jump{self.jumps}:; // Begin body of loop")
        beginJump = self.jumps
        self.jumps += 1
        lines, count, exprResultVar = self.convertExpr(expr.expr, lines, count, mapVars)
        lines.extend([f"{resultVar} += {exprResultVar};"])

        for loopState, loopCond in zip(loopStateVars, reversed(loopCondVars)):
            lines.extend([f"{loopState}++;", f"if ({loopState} < {loopCond})", f"goto _jump{beginJump};", f"{loopState} = 0;"])

        lines.pop()
        lines.append("// End body of loop")
        return count

    def convertAndOr(self, expr: ASTtype, lines: list[str], count: int, mapVars: dict[str, str]) -> tuple[int, int]:
        resultVar = f"_{count}"
        count += 1
        lines, count, lVar = self.getVarName(expr.left, lines, count, mapVars)
        lines.extend([f"bool {resultVar} = {lVar};", f"if (0 {'=' if expr.token.text == '&&' else '!'}= {lVar})", f"goto _jump{self.jumps};"])
        endJump = self.jumps
        self.jumps += 1

        lines, count, rVar = self.getVarName(expr.right, lines, count, mapVars)
        lines.extend([f"{resultVar} = {rVar};", f"_jump{endJump}:;"])
        return count, resultVar


    def convertExprs(self, expr: ASTtype, lines: list[str], count: int, mapVars: dict[str, str]) -> int:
        structName = self.arrayTypeToC(expr)                
        elements = []
        for exp in expr.vals:
            lines, count, resultVar = self.convertExpr(exp, lines, count, mapVars)
            elements.append(resultVar)

        lines.append(f"{structName} _{count};")
        structVar = f"_{count}"
        count += 1
        lines.extend([f"{structVar}.d0 = {len(expr.vals)};", 
                        f"{structVar}.data = jpl_alloc(sizeof({self.arrayTypeToC(expr.vals[0])}) * {len(expr.vals)});"])
        index = 0
        for i in elements:
            lines.append(f"{structVar}.data[{index}] = {i};")
            index += 1
        return count

    def convertArrayExpr(self, expr: ASTtype, lines: list[str], count: int, mapVars: dict[str, str]) -> int:
        arrVar = None
        if not isinstance(expr.var, VarExpr):
            lines, count, arrVar = self.getVarName(expr.var, lines, count, mapVars)
        
        index_vars = []
        for e in expr.list:
            lines, count, idxVar = self.convertExpr(e, lines, count, mapVars)
            index_vars.append(idxVar)

        if arrVar is None:
            arrVar = mapVars[expr.var.token.text]

        for dim_idx, idxVar in enumerate(index_vars):
            dim_size_var = f"{arrVar}.d{dim_idx}"
            lines.extend([f"if ({idxVar} >= 0)", f"goto _jump{self.jumps};", "fail_assertion(\"negative array index\");", f"_jump{self.jumps}:;"])
            self.jumps += 1
            lines.extend([f"if ({idxVar} < {dim_size_var})", f"goto _jump{self.jumps};", "fail_assertion(\"index too large\");", f"_jump{self.jumps}:;"])
            self.jumps += 1

        lines.append(f"int64_t _{count} = 0;")
        flat_idx_var = f"_{count}"
        count += 1

        for dim_idx, idxVar in enumerate(index_vars):
            lines.append(f"{flat_idx_var} *= {arrVar}.d{dim_idx};")
            lines.append(f"{flat_idx_var} += {idxVar};")

        lines.append(f"{self.toCType(expr.type, True)} _{count} = {arrVar}.data[{flat_idx_var}];")
        count += 1

        return count

    def convertIfExpr(self, ifE: IfExpr, lines: list[str], count: int, mapVars: dict[str, str]):
        lines, count, condVar = self.convertExpr(ifE.condExpr, lines, count, mapVars)
        resultVar = f"_{count}"
        count += 1
        lines.append(f"{self.arrayTypeToC(ifE)} {resultVar};")
        elseJump = f"_jump{self.jumps}"
        self.jumps += 1
        lines.extend([f"if (!{condVar})", f"goto {elseJump};"])
        lines, count, exprResultVar = self.convertExpr(ifE.thenExpr, lines, count, mapVars)
        exitJump = f"_jump{self.jumps}"
        self.jumps += 1
        lines.extend([f"{resultVar} = {exprResultVar};", f"goto {exitJump};", f"{elseJump}:;"])
        lines, count, exprResultVar = self.convertExpr(ifE.elseExpr, lines, count, mapVars)
        lines.extend([f"{resultVar} = {exprResultVar};", f"{exitJump}:;"])
        
        return count, resultVar

    # Returns what an ArrayType would look like in C
    def arrayTypeToC(self, expr: Expr, unconfirmed: bool = True) -> str:
        if unconfirmed and not isinstance(expr.type, ArrayType):
            return self.toCType(expr.type)
        
        if unconfirmed:
            structName = f"{self.toCType(expr.type, True)}"
        elif isinstance(expr, ArrayType):
            structName = f"_a{expr.dims}_{self.toCType(expr.type, True)}"
        else:
            structName = f"_a1_{self.toCType(expr.type, True)}"

        if not self.builtinStruct.__contains__(structName) :
            structLines = self.createArrStruct(expr, structName, unconfirmed) # last was isinstance(expr, Exprs)
            if structLines not in self.structList:
                self.structList.append(structLines)
        return structName

    # When an ArrayType is passed into this, it gives the type of its deepest elements unless it's an array of int in which case it returns the special struct
    def toCType(self, type: Type, findArrayStruct: bool = False) -> str:
        if isinstance(type, IntType):
            return "int64_t"
        if isinstance(type, FloatType):
            return "double"
        if isinstance(type, BoolType):
            return "bool"
        if isinstance(type, VoidType):
            return "void_t"
        if isinstance(type, ArrayType):
            if findArrayStruct:
                return self.arrayTypeToC(type, False)
            return self.toCType(type.type)
        return type.typeName.text

    def findStructName(self, structLines: list[str]) -> str | None:
        import re
        for line in reversed(structLines):
            m = re.match(r"\}\s*(\w+)\s*;", line.strip())
            if m:
                return m.group(1)
        return None

    def findDependencies(self, structLines: list[str], allNames: set[str]) -> set[str]:
        import re
        structName = self.findStructName(structLines)
        deps = set()
        for line in structLines:
            for other in allNames:
                if other != structName and re.search(rf"\b{re.escape(other)}\b ", line):
                    deps.add(other)
        return deps

    def sortStructs(self) -> None:
        import heapq
        byName = {self.findStructName(s): s for s in self.structList}
        names = set(byName)
        remaining = {n: self.findDependencies(byName[n], names) for n in names}
        ready = [n for n, deps in remaining.items() if not deps]
        heapq.heapify(ready)
        result = []
        expectLen = len(byName)

        empty = False
        while ready:
            n = heapq.heappop(ready)
            result.append(byName[n])
            if len(ready) == 0:
                empty = True
            for other, deps in remaining.items():
                if n in deps:
                    deps.remove(n)
                if not deps and empty and n != other:
                    heapq.heappush(ready, other)

            if remaining.__contains__(n):
                remaining.pop(n)
            for struct in ready:
                if remaining.__contains__(struct):     
                    remaining.pop(struct)
            empty = False

        if len(result) != expectLen:
            raise ValueError("Circular dependency between structs")

        self.structList = result