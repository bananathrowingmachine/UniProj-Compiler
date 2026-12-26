from __future__ import annotations
from enum import StrEnum, IntEnum
from dataclasses import dataclass
from collections.abc import Iterable

def exceptionMsg(msg: str, token: Token) -> str:
    import sys
    split = sys.argv[1].split("/") # TODO allow \ too?
    return f"{split[len(split)-1]}:{token.startPos[0]}:{token.startPos[1]}: {msg}"

#what's up with the two let cmd/stmt
class TokenTypes(StrEnum):
    ARRAY = r'(?<![a-zA-Z_])array\b'
    ASSERT = r'(?<![a-zA-Z_])assert\b'
    BOOL = r'(?<![a-zA-Z_])bool\b'
    COLON = r':'
    COMMA = r','
    DOT = r'\.'
    ELSE = r'(?<![a-zA-Z_])else\b'
    END_OF_FILE = 'EOF'
    EQUALS = r'='
    FALSE = r'(?<![a-zA-Z_])false\b'
    FLOAT = r'(?<![a-zA-Z_])float\b'
    FLOATVAL = r'([0-9]+\.|\.[0-9])[0-9]*'
    FN = r'(?<![a-zA-Z_])fn\b'
    IF = r'(?<![a-zA-Z_])if\b'
    IMAGE = r'(?<![a-zA-Z_])image\b'
    INT = r'(?<![a-zA-Z_])int\b'
    INTVAL = r'[0-9]+'
    LCURLY = r'\{'
    LET = r'(?<![a-zA-Z_])let\b'
    LPAREN = r'\('
    LSQUARE = r'\['
    NEWLINE = r'\n'
    OP = r'\+|-|\*|/|%|<=|>=|==|!=|&&|\|\||<|>|!'
    PRINT = r'(?<![a-zA-Z_])print\b'
    RCURLY = r'\}'
    READ = r'(?<![a-zA-Z_])read\b'
    RETURN = r'(?<![a-zA-Z_])return\b'
    RPAREN = r'\)'
    RSQUARE = r'\]'
    SHOW = r'(?<![a-zA-Z_])show\b'
    STRING = r'".*?"'
    STRUCT = r'(?<![a-zA-Z_])struct\b'
    SUM = r'(?<![a-zA-Z_])sum\b'
    THEN = r'(?<![a-zA-Z_])then\b'
    TIME = r'(?<![a-zA-Z_])time\b'
    TO = r'(?<![a-zA-Z_])to\b'
    TRUE = r'(?<![a-zA-Z_])true\b'
    VARIABLE = r'[a-zA-Z]\w*'
    VOID = r'(?<![a-zA-Z_])void\b'
    WRITE = r'(?<![a-zA-Z_])write\b'

    @classmethod
    def standard_types(cls):
        special = {cls.END_OF_FILE, cls.NEWLINE, cls.INTVAL, cls.VARIABLE, cls.FLOATVAL, cls.DOT, cls.STRING, cls.EQUALS}
        return [t for t in cls if t not in special]

    @classmethod
    def left_brackets(cls):
        return [cls.LPAREN, cls.LSQUARE, cls.LCURLY]

    @classmethod
    def right_brackets(cls):
        return [cls.RPAREN, cls.RSQUARE, cls.RCURLY]

class Targets(IntEnum):
    MAIN = 0
    FUNC = 1
    STRUCT = 2

class Token():
    def __init__(self, type, startPos, endPos, text):
        self.type: TokenTypes = type
        self.startPos: tuple[int, int] = startPos
        self.endPos: tuple[int, int] = endPos
        self.text: str = text 

    def __repr__(self) -> str:
        return f"{self.type.name}({self.text!r})"

class ASTtype:
    pass

class Expr(ASTtype):
    pass

class Cmd(ASTtype):
    pass

class Type(ASTtype):
    pass

class Stmt(ASTtype):
    pass

class LValue(ASTtype):
    pass

class Binding(ASTtype):
    pass

@dataclass
class BoolType(Type):
    type: Token | None = None

    def __str__(self):
        return "(BoolType)"

@dataclass
class IntType(Type):
    type: Token | None = None

    def __str__(self):
        return "(IntType)"

@dataclass
class FloatType(Type):
    type: Token | None = None

    def __str__(self):
        return "(FloatType)"

@dataclass
class ArrayType(Type):
    type: Type
    dims: int

    def __str__(self):
        return f"(ArrayType {self.type} {self.dims})"

@dataclass
class VarType(Type):
    type: str
    typeName: Token
    
    def __str__(self):
        return f"({self.type} {self.typeName.text})"

@dataclass
class VoidType(Type):
    type: Token | None = None

    def __str__(self):
        return "(VoidType)"

class IntExpr(Expr):
    def __init__(self, token: Token):
        temp = int(token.text)
        if not (temp < 2 << 63 - 1 and temp > -2 << 63):
            raise Exception("Int value out of range")
        self.token = token
        self.intval = temp
        self.type = None

    def __str__(self):
        if self.type is not None:
            return f"(IntExpr {self.type} {self.intval})"
        return f"(IntExpr {self.intval})"

class FloatExpr(Expr):
    # need to check for float infinity
    def __init__(self, token: Token):
        import math
        if math.isinf(float(token.text)):
            raise Exception("Float value out of range")
        
        temp = math.floor(float(token.text))
        if not (temp < 2 << 63 - 1 and temp > -2 << 63):
            raise Exception("Int value out of range")
        self.token = token
        self.intval = temp
        self.type = None

    def __str__(self):
        if self.type is not None:
            return f"(FloatExpr {self.type} {self.intval})"
        return f"(FloatExpr {self.intval})"

@dataclass
class TrueExpr(Expr):
    token: Token
    type: Type = None
    def __str__(self):
        if self.type is not None:
            return f"(TrueExpr {self.type})"
        return f"(TrueExpr)"

@dataclass
class FalseExpr(Expr):
    token: Token
    type: Type = None
    def __str__(self):
        if self.type is not None:
            return f"(FalseExpr {self.type})"
        return f"(FalseExpr)"

@dataclass
class VarExpr(Expr):
    token: Token
    type: Type = None
    def __str__(self):
        if self.type is not None:
            return f"(VarExpr {self.type} {self.token.text})"
        return f"(VarExpr {self.token.text})"

@dataclass
class VoidExpr(Expr):
    token: Token
    type: Type = None
    def __str__(self):
        if self.type is not None:
            return "(VoidExpr (VoidType))"
        return "(VoidExpr)"

@dataclass
class StructLiteralExpr(Expr):
    token: Token
    list: list[Expr]
    type: Type = None

    def __str__(self):
        asString = f"(StructLiteralExpr"
        if self.type is not None:
            asString += f" {self.type}"
        asString += f" {self.token.text}"
        for expr in self.list:
            asString += f" {expr}"
        asString += ")"
        return asString

@dataclass
class DotExpr(Expr):
    expr: Expr
    token: Token
    type: Type = None

    def __str__(self):
        if self.type is not None:
            return f"(DotExpr {self.type} {self.expr} {self.token.text})"
        return f"(DotExpr {self.expr} {self.token.text})"

class ArrayExpr(Expr):
    def __init__(self, var, list, token):
        self.var: Expr = var
        self.list: Exprs = list
        self.token: Token = token
        self.type: Type = None

    def __str__(self):
        asString = f"(ArrayIndexExpr"
        if self.type is not None:
            asString += f" {self.type}"
        asString += f" {self.var}"
        for expr in self.list:
            asString += f" {expr}"
        asString += ")"
        return asString

@dataclass
class IfExpr(Expr):
    condExpr: Expr
    thenExpr: Expr
    elseExpr: Expr
    type: Type = None

    def __str__(self):
        if self.type is not None:
            return f"(IfExpr {self.type} {self.condExpr} {self.thenExpr} {self.elseExpr})"
        return f"(IfExpr {self.condExpr} {self.thenExpr} {self.elseExpr})"

@dataclass
class VarParenExpr(Expr):
    var: Token
    list: Exprs
    type: Type = None

    def __str__(self):
        if self.type is not None:
            asString = f"(CallExpr {self.type} {self.var.text}"
        else:
            asString = f"(CallExpr {self.var.text}"
        for expr in self.list:
            asString += f" {expr}"
        asString += ")"
        return asString

@dataclass
class Exprs(Expr):
    vals: list[Expr]
    token: Token
    type: Type = None

    def __str__(self):
        asString = "(ArrayLiteralExpr"
        if self.type is not None:
            asString += f" {self.type}"
        for expr in self.vals:
            asString += f" {expr}"
        asString += ")"
        return asString

    def __iter__(self):
        return iter(self.vals)

@dataclass
class BinopExpr(Expr):
    left: Expr
    right: Expr
    token: Token
    type: Type = None

    def __str__(self):
        if self.type is not None:
            return f"(BinopExpr {self.type} {self.left} {self.token.text} {self.right})"
        return f"(BinopExpr {self.left} {self.token.text} {self.right})"

@dataclass
class UnopExpr(Expr):
    expr: Expr
    token: Token
    type: Type = None

    def __str__(self):
        if self.type is not None:
            return f"(UnopExpr {self.type} {self.token.text} {self.expr})"
        return f"(UnopExpr {self.token.text} {self.expr})"

@dataclass
class ArrayLoopExpr(Expr):
    vars: list[Token]
    exprs: list[Exprs]
    expr: Expr
    token: Token
    type: Type = None

    def __str__(self):
        if self.type is not None:
            asString = f"(ArrayLoopExpr {self.type}"
        else:
            asString = f"(ArrayLoopExpr"
        for idx in range(len(self.vars)):
            asString += f" {self.vars[idx].text} {self.exprs[idx]}"
        return asString + f" {self.expr})"

@dataclass
class TensorContractionExpr(Expr):
    vars: list[Token]
    exprs: list[Exprs]
    expr: SumLoopExpr
    token: Token
    topSorted: list[str]
    edges: set[(str, str)]
    type: Type = None
    

@dataclass
class SumLoopExpr(Expr):
    vars: list[Token]
    exprs: list[Exprs]
    expr: Expr
    token: Token
    type: Type = None

    def __str__(self):
        if self.type is not None:
            asString = f"(SumLoopExpr {self.type}"
        else:
            asString = f"(SumLoopExpr"
        for idx in range(len(self.vars)):
            asString += f" {self.vars[idx].text} {self.exprs[idx]}"
        return asString + f" {self.expr})"

@dataclass
class LValueVar(LValue):
    var: Token
    def __str__(self):
        return f"(VarLValue {self.var.text})"

@dataclass
class LValueArr(LValue):
    var: Token
    arr: list[Token]

    def __str__(self):
        asString = f"(ArrayLValue {self.var.text}"
        for var in self.arr:
            asString += f" {var.text}"
        asString += ")"
        return asString

@dataclass
class LValBind(Binding):
    var: LValue
    type: Type

    def __str__(self):
        return f"{self.var} {self.type}"

@dataclass
class ReadCmd(Cmd):
    file: Token
    lvalue: LValue
    def __str__(self):
        return f"(ReadCmd {self.file.text} {self.lvalue})"

@dataclass
class WriteCmd(Cmd):
    expr: Expr
    file: Token
    def __str__(self):
        return f"(WriteCmd {self.expr} {self.file.text})"

@dataclass
class LetCmd(Cmd):
    var_name: LValue
    expr: Expr
    def __str__(self):
        return f"(LetCmd {self.var_name} {self.expr})"

@dataclass
class AssertCmd(Cmd):
    expr: Expr
    message: Token
    def __str__(self):
        return f"(AssertCmd {self.expr} {self.message.text})"

@dataclass
class PrintCmd(Cmd):
    message: Token
    def __str__(self):
        return f"(PrintCmd {self.message.text})"

@dataclass
class ShowCmd(Cmd):
    expr: Expr
    def __str__(self):
        return f"(ShowCmd {self.expr})"

@dataclass
class TimeCmd(Cmd):
    cmd: Cmd
    def __str__(self):
        return f"(TimeCmd {self.cmd})"

@dataclass
class FnCmd(Cmd):
    name: Token
    args: list[Binding]
    type: Type
    body: list[Stmt]

    def __str__(self):
        asString = f"(FnCmd {self.name.text} ((" #{self.args} {self.type} {self.body})" #or something to that affect...
        for binding in self.args:
            asString += f"{binding} "
        asString = asString.rstrip() + f")) {self.type}"
        for stmt in self.body:
            asString += f" {stmt}"
        asString += ")"
        return asString


@dataclass
class StructCmd(Cmd):
    name: Token
    fields: list[tuple[Token, Type]]

    def __str__(self):
        fieldStr = f"(StructCmd {self.name.text}"
        for field in self.fields:
            fieldStr += f" {field[0].text} {field[1]}"
        return fieldStr + ")"

@dataclass
class AssertStmt(Stmt):
    expr: Expr
    message: Token

    def __str__(self):
        return f"(AssertStmt {self.expr} {self.message.text})"

@dataclass
class ReturnStmt(Stmt):
    expr: Expr
    token: Token

    def __str__(self):
        return f"(ReturnStmt {self.expr})"

@dataclass
class LetStmt(Stmt):
    var_name: LValue
    expr: Expr

    def __str__(self):
        return f"(LetStmt {self.var_name} {self.expr})"

@dataclass
class StructArgs():
    args: list[tuple[str, Type]]

class FuncArgs():
    args: list[Type]
    returnType: Type

    def __init__(self, args: list[Type] | list[Binding], returnType: Type):
        if args and isinstance(args[0], Binding):
            self.args = [victim.type for victim in args]  
        else:
            self.args = args
        self.returnType = returnType
    
