from classdefs import *
import copy

class TypeChecker:
    def __init__(self):
        self.environment: dict[str, StructArgs | Type] = {
            "rgba": StructArgs([("r", FloatType()), ("g", FloatType()), ("b", FloatType()), ("a", FloatType())]),
            # these functions take 1 float arg
            "sqrt": FuncArgs([FloatType()], FloatType()), "exp": FuncArgs([FloatType()], FloatType()),
            "sin": FuncArgs([FloatType()], FloatType()), "cos": FuncArgs([FloatType()], FloatType()),
            "tan": FuncArgs([FloatType()], FloatType()), "asin": FuncArgs([FloatType()], FloatType()),
            "acos": FuncArgs([FloatType()], FloatType()), "atan": FuncArgs([FloatType()], FloatType()),
            "log": FuncArgs([FloatType()], FloatType()),
            # these functions take 2 float arguments
            "pow": FuncArgs([FloatType(), FloatType()], FloatType()), 
            "atan2": FuncArgs([FloatType(), FloatType()], FloatType()),
            # takes 1 int argument
            "to_float": FuncArgs([IntType()], FloatType()),
            # takes 1 float argument
            "to_int": FuncArgs([FloatType()], IntType()),
            "args": ArrayType(IntType(), 1),
            "argnum": IntType()
            }
        self.scopeEnv: dict[str, StructArgs | Type] = {}
        self.rgbaStructArrType = ArrayType(VarType("StructType", Token(TokenTypes.VARIABLE, (0, 0), (0, 0), "rgba")), 2)
        
    def typecheckExprs(self, node: ASTtype):
        if len(node.vals) == 0:
            raise Exception(exceptionMsg("Empty array constructor not allowed", node.token))
        listType = None
        for expr in node.vals:
            t = self.typeOf(expr).type
            if listType is None:
                listType = t
            elif str(t) != str(listType):
                raise Exception(exceptionMsg("Mismatched type in list", expr.token))

        node.type = ArrayType(listType, 1)

    def typecheckDotExpr(self, node: ASTtype):
        e_type = self.typeOf(node.expr).type
        if type(e_type) != VarType:
            raise Exception(exceptionMsg("Can only access fields of structs", e_type.token))

        if e_type.typeName.text in self.environment:
            fields = self.environment[e_type.typeName.text].args
        elif e_type.typeName.text in self.scopeEnv:
            fields = self.scopeEnv[e_type.typeName.text].args
        else:
            raise Exception(exceptionMsg("This variable has not been defined", e_type.typeName))
        for field in fields:
            if node.token.text == field[0]:
                node.type = field[1]
        if node.type is None:
            raise Exception(exceptionMsg("Not a valid field", node.token))   

    def typecheckArrayIdx(self, node: ASTtype):
        variable = self.typeOf(node.var)
        if type(variable.type) not in [VarType, Exprs, ArrayType]:
            raise Exception(exceptionMsg("Can only '[]' to arrays", node.token))

        self.typeOf(node.list)
        if variable.type.dims != len(node.list.vals):
            print(node.list.type.dims)
            print(len(node.list.vals))
            raise Exception(exceptionMsg("Mismatched number of indexes", node.token))

        node.type = variable.type.type # .type says it's arraytype .type.type gives type of the array
        for exp in node.list:
            e_type = self.typeOf(exp).type
            if type(e_type) != IntType:
                raise Exception(exceptionMsg("Array index must be int", exp.token))
            if type(exp) == VarExpr and (exp.token.text not in self.environment and exp.token.text not in self.scopeEnv):
                raise Exception(exceptionMsg(f"Index variable '{exp.token.text}' has not been defined", exp.token))

    def typecheckBinop(self, node: ASTtype):
        left = self.typeOf(node.left).type
        right = self.typeOf(node.right).type

        if not isinstance(left, type(right)):
            raise Exception(exceptionMsg("Mismatched types", node.token))
        
        if node.token.text in {"&&", "||"}:
            if type(left) != type(BoolType()):
                raise Exception(exceptionMsg("Wrong type for boolean expression", node.token))
            node.type = left
        elif node.token.text in {">", "<", "<=", ">="}:
            if not isinstance(left, (IntType, FloatType)):
                raise Exception(exceptionMsg("Wrong type for comparison expression", node.token))
            node.type = BoolType()
        elif node.token.text in {"==", "!="}:
            if not isinstance(left, (IntType, FloatType, BoolType)):
                raise Exception(exceptionMsg("Wrong type for comparison expression", node.token))
            node.type = BoolType()
        else:
            if not isinstance(left, (IntType, FloatType)):
                raise Exception(exceptionMsg("Wrong type for additive expression", node.token))
            node.type = left

    def typecheckUnop(self, node: ASTtype):
        etype = self.typeOf(node.expr).type

        if node.token.text == "!":
            if type(etype) != type(BoolType()):
                raise Exception(exceptionMsg("Expected boolean for ! operator", node.token))
        elif type(etype) not in [type(IntType()), type(FloatType())]:
            raise Exception(exceptionMsg("Expected int or float for - operator", node.token))

        node.type = etype

    def typecheckVarParen(self, node: ASTtype):
        if node.var.text not in self.environment and node.var.text not in self.scopeEnv:
            raise Exception(exceptionMsg("Such a function has not been defined", node.var))
        
        args = self.environment[node.var.text].args
        rType = self.environment[node.var.text].returnType
        for arg in node.list.vals:
            self.typeOf(arg)
        if len(args) != len(node.list.vals):
            raise Exception(exceptionMsg("Mismatching arguments in function call", node.var))
        
        for idx in range(len(args)):
            if str(args[idx]) != str(node.list.vals[idx].type):
                raise Exception(exceptionMsg("Mismatched types in function call", node.var))
        node.type = rType

    def typecheckIf(self, node: ASTtype):
        condType = self.typeOf(node.condExpr).type
        if type(condType) != type(BoolType()):
            raise Exception(exceptionMsg("Conditional must be a bool", node.condExpr.token))
        
        thenType = self.typeOf(node.thenExpr).type
        elseType = self.typeOf(node.elseExpr).type
        if type(thenType) != type(elseType):
            raise Exception(exceptionMsg("Mismatching types for if branches", node.thenExpr.token))
        node.type = thenType

    def typecheckArrayLoop(self, node: ASTtype):
        if len(node.vars) == 0:
            raise Exception(exceptionMsg("Array cannot be empty", node.token))
        for arrExprs in node.exprs:
            idxType = self.typeOf(arrExprs).type
            if type(idxType) != IntType:
                raise Exception(exceptionMsg(f"Loop bound '{arrExprs.token.text}' must be an integer", arrExprs.token))

        oldEnv = dict(self.environment)
        for idx in range(len(node.vars)):
            if node.vars[idx].text in self.environment:
                raise Exception(exceptionMsg(f"Binding '{node.vars[idx].text}' twice", node.vars[idx]))
            self.environment[node.vars[idx].text] = node.exprs[idx].type
        
        self.typeOf(node.expr)
        self.environment = copy.deepcopy(oldEnv)

        if not isinstance(arrExprs.type, IntType):
            raise Exception(exceptionMsg("Loop bound is not an integer", node.token))
        node.type = ArrayType(node.expr.type, len(node.vars))
        return node

    def typecheckSumLoop(self, node: ASTtype):
        if len(node.vars) == 0:
            raise Exception(exceptionMsg("Array cannot be empty", node.token))
        for arrExprs in node.exprs:
            idxType = self.typeOf(arrExprs).type
            if type(idxType) != IntType:
                raise Exception(exceptionMsg(f"Loop bound '{arrExprs.token.text}' must be an integer", arrExprs.token))

        oldEnv = dict(self.environment)       
        for idx in range(len(node.vars)):
            if node.vars[idx].text in self.environment:
                raise Exception(exceptionMsg(f"Binding '{node.vars[idx].text}' twice", node.vars[idx]))
            self.environment[node.vars[idx].text] = node.exprs[idx].type
        
        e_type = self.typeOf(node.expr).type
        if type(e_type) not in [IntType, FloatType]:
            raise Exception(exceptionMsg(f"Cannot sum[] over {e_type}", ))
        #self.scopeEnv = {}
        self.environment = copy.deepcopy(oldEnv)
        
        node.type = node.expr.type
        return node

    def typecheckStruct(self, node: ASTtype):
        if self.inEnv(node.name.text):
            raise Exception(exceptionMsg(f"Binding variable '{node.name.text}' twice", node.name))
        
        f_list = []
        t_list = []
        for field in node.fields:
            if field[0].text in f_list:
                raise Exception(exceptionMsg(f"Binding field '{field[0].text}' twice", field[0]))
            if type(field[1].type) == VarType and not self.inEnv(field[1].type.typeName.text):
                raise Exception(exceptionMsg(f"Unknown type '{field[1].type.typeName.text}'", field[1].type.typeName))
            elif field[1].type == 'StructType' and not self.inEnv(field[1].typeName.text):
                raise Exception(exceptionMsg(f"Unknown type '{field[1].typeName.text}'", field[1].typeName))
            
            f_list.append(field[0].text)
            t_list.append(field[1])
        self.environment[node.name.text] = StructArgs(list(zip(f_list, t_list)))

    def typecheckFnCmd(self, node):
        if self.inEnv(node.name.text):
            raise Exception(exceptionMsg(f"Function '{node.name.text}' shadows another variable", node.name))

        self.environment[node.name.text] = FuncArgs(node.args, node.type)
        oldEnv = dict(self.environment)
        # Need to first make sure nothing in args shadows var in env!
        for arg in node.args:
            argToken = arg.var.var
            if self.inEnv(argToken.text):
                raise Exception(exceptionMsg(f"Binding variables '{argToken.text}' twice", argToken))
            self.environment[argToken.text] = arg.type
            if type(arg.var) == LValueArr:
                for var in arg.var.arr:
                    if self.inEnv(var.text):
                        raise Exception(exceptionMsg(f"Cannot redefine '{var.text}'", var))
                    self.environment[var.text] = IntType() 
        expect_type = node.type
        returns = False
        for stmt in node.body:
            r_type = self.typeOf(stmt).expr.type
            if type(stmt) == ReturnStmt:
                returns = True
                if type(r_type) != type(expect_type):
                    raise Exception(exceptionMsg(f"Return statment returns {r_type}, expected {expect_type}", stmt.token))
        
        if not isinstance(expect_type, VoidType) and returns == False:
            raise Exception(exceptionMsg(f"Expected {expect_type} but nothing was returned", node.name))
        self.environment = copy.deepcopy(oldEnv)
        return node

    def typecheckLet(self, node, name_node):
        if self.inEnv(name_node.var.text):
            raise Exception(exceptionMsg(f"Cannot redefine '{name_node.var.text}'", name_node.var))
        
        self.typeOf(node.expr)
        self.environment[name_node.var.text] = node.expr.type

        if isinstance(name_node, LValueArr):
            for var in name_node.arr:
                if self.inEnv(var.text):
                    raise Exception(exceptionMsg(f"Cannot redefine '{var.text}'", var))
                self.environment[var.text] = IntType()

            if not isinstance(node.expr.type, ArrayType):
                raise Exception(exceptionMsg("Attempting to bind array to non-array expression", name_node.var))
            if len(name_node.arr) != node.expr.type.dims:
                raise Exception(exceptionMsg(f"Mismatching indexes", name_node.var))
        return node

    def typecheckRead(self, node):
        if self.inEnv(node.lvalue.var.text):
            raise Exception(exceptionMsg(f"Cannot redefine '{node.var.text}'", node.var))
        
        self.environment[node.lvalue.var.text] = self.rgbaStructArrType
        if isinstance(node.lvalue, LValueArr):
            for var in node.lvalue.arr:
                if self.inEnv(var.text):
                    raise Exception(exceptionMsg(f"Cannot redefine '{var.text}'", var))
                self.environment[var.text] = IntType()

            if len(node.lvalue.arr) != 2:
                raise Exception(exceptionMsg("Must bind a rank-2 rgba array", node.lvalue.var))

    def typecheckVarExpr(self, node):
        if node.token.text in self.environment:
            v_type = self.environment[node.token.text]
        elif node.token.text in self.scopeEnv:
            v_type = self.scopeEnv[node.token.text]
        else:
            raise Exception(exceptionMsg(f"Variable '{node.token.text}' has not been defined", node.token))
        node.type = v_type

    def typeOf(self, node: ASTtype) -> ASTtype:
        match node:
            case IntExpr():
                node.type = IntType()
            case FloatExpr():
                node.type = FloatType()
            case TrueExpr():
                node.type = BoolType()
            case FalseExpr():
                node.type = BoolType()
            case VoidExpr():
                node.type = VoidType()
            case Exprs():
                self.typecheckExprs(node)
            case DotExpr():
                self.typecheckDotExpr(node)  
            case ArrayExpr():
                self.typecheckArrayIdx(node)
            case BinopExpr():
                self.typecheckBinop(node)
            case UnopExpr():
                self.typecheckUnop(node)
            case VarExpr():
                self.typecheckVarExpr(node)
            case LetCmd():
                return self.typecheckLet(node, node.var_name)
            case StructLiteralExpr():
                if not self.inEnv(node.token.text):
                    raise Exception("This is not a valid struct", node.token)
                node.type = VarType("StructType", node.token)
                for expr in node.list:
                    self.typeOf(expr)
            case VarParenExpr():
                self.typecheckVarParen(node)
                return node
            case IfExpr():
                self.typecheckIf(node)
            case ArrayLoopExpr():  
                return self.typecheckArrayLoop(node)
            case SumLoopExpr():
                return self.typecheckSumLoop(node)
            case LetStmt():
                return self.typecheckLet(node, node.var_name)
            case AssertStmt():
                e_type = self.typeOf(node.expr).type
                if type(e_type) != type(BoolType()):
                    raise Exception(exceptionMsg(f"Assert condition must be a bool, not a {e_type}", node.message))
            case StructCmd():
                self.typecheckStruct(node)
            case FnCmd():
                return self.typecheckFnCmd(node)
            case ReadCmd():
                self.typecheckRead(node)
            case WriteCmd():
                e_type = self.typeOf(node.expr).type
                if (type(e_type) != ArrayType 
                    or e_type.dims < 2 or type(e_type.type) != VarType or e_type.type.typeName.text != 'rgba'):
                    raise Exception(exceptionMsg("Can only write arrays of rgba to a file", node.file))
            case ShowCmd():
                node.type = self.typeOf(node.expr).type
            case AssertCmd():
                node.type = self.typeOf(node.expr).type
                if not isinstance(node.type, BoolType):
                    raise Exception(exceptionMsg(f"Assert expressions must return a boolean.", node.message))
                   
        # Don't want to perform this for ArrayLoopExpr or SumLoopExpr! (so we return in the switch statement)
        field_list = vars(node)
        for k in field_list:
            if isinstance(field_list[k], ASTtype):
                self.typeOf(field_list[k])
        return node

    @classmethod
    def typeChecker(cls, commands: list[Cmd]) -> list[Cmd]:
        typesCls = cls()
        outCommands = []
        for victim in commands:
            outCommands.append(typesCls.typeOf(victim))
        return outCommands, typesCls.environment

    def inEnv(self, variable: str):
        return variable in self.environment or variable in self.scopeEnv