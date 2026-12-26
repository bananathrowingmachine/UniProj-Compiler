from classdefs import *

def expectNewline(token: Token):
    if token.type.name != TokenTypes.NEWLINE.name:
        raise Exception(exceptionMsg(f"Expected newline after {token.type.name}", token))

def findToken(tokens: list[Token], i: int, type: TokenTypes, crash = True):
    if crash:
        try:
            while tokens[i].type.name != type.name:
                i += 1
        except:
            raise Exception(exceptionMsg(f"Expected {type.name}", tokens[i-1]))
    else:
        while i < len(tokens) and tokens[i].type.name != type.name:
            i += 1
    return i

def findTopLevelDelimiter(tokens: list[Token], start_idx: int, right: TokenTypes) -> int:
    parenLevel = 0
    idx = start_idx
    while idx < len(tokens):
        if parenLevel == 0 and (tokens[idx].type.name == TokenTypes.COMMA.name or tokens[idx].type.name == right.name):
            return idx
        if tokens[idx].type in TokenTypes.left_brackets():
            parenLevel += 1
        elif tokens[idx].type in TokenTypes.right_brackets():
            parenLevel -= 1
        idx += 1
    return idx

def parseCommaSeparated(tokens: list[Token], i: int, right: TokenTypes) -> tuple[list[Expr], int]:
    exprs = []
    if tokens[i].type.name == right.name:
        return exprs, i  
    index = i
    while True:
        expr, index = parsePrefixOps(tokens, index,  findTopLevelDelimiter(tokens, index, right) - 1)
        exprs.append(expr)
        if tokens[index + 1].type.name == right.name:
            return exprs, index + 1
        if tokens[index + 1].type.name != TokenTypes.COMMA.name:
            raise Exception(exceptionMsg("Expected comma", tokens[index + 1]))
        index += 2

def arrayElements(tokens: list[Token], i: int):
    exprList = []
    varList = []
    while tokens[i].type.name != TokenTypes.RSQUARE.name:
        if tokens[i].type.name != TokenTypes.VARIABLE.name:
            raise Exception(exceptionMsg("Expected variable", tokens[i]))
        varList.append(tokens[i])
        if tokens[i+1].type.name != TokenTypes.COLON.name:
            raise Exception(exceptionMsg("Expected colon", tokens[i+1]))
        
        expr, i = parsePrefixOps(tokens, i+2, findTopLevelDelimiter(tokens, i + 2, TokenTypes.RSQUARE) - 1) 
        exprList.append(expr)
        i += 1
        if tokens[i].type.name == TokenTypes.RSQUARE.name:
            break
        elif tokens[i].type.name != TokenTypes.COMMA.name:
            raise Exception(exceptionMsg("Expected comma", tokens[i+1]))
        i += 1
        
    return varList, exprList, i

def parseExpr(tokens: list[Token], i: int):
    expr = None
    match tokens[i].type.name:
        case TokenTypes.LPAREN.name:
            parenLevel = 1 
            idx = i
            while parenLevel != 0:
                idx += 1
                if tokens[idx].type.name == TokenTypes.LPAREN.name:
                    parenLevel += 1
                elif tokens[idx].type.name == TokenTypes.RPAREN.name:
                    parenLevel -= 1
            expr, i = parsePrefixOps(tokens, i+1, idx-1)
            i += 1
        case TokenTypes.LSQUARE.name:
            sqrIdx = i
            exprs, i = parseCommaSeparated(tokens, i + 1, TokenTypes.RSQUARE)
            expr = Exprs(exprs, tokens[sqrIdx])
        case TokenTypes.INTVAL.name:
            expr = IntExpr(tokens[i])
        case TokenTypes.FLOATVAL.name:
            expr = FloatExpr(tokens[i])
        case TokenTypes.TRUE.name:
            expr = TrueExpr(tokens[i])
        case TokenTypes.FALSE.name:
            expr = FalseExpr(tokens[i])
        case TokenTypes.VARIABLE.name:
            result = None
            if tokens[i+1].type.name == TokenTypes.LCURLY.name:
                varIdx = i
                exprs, i = parseCommaSeparated(tokens, i+2, TokenTypes.RCURLY)
                result = StructLiteralExpr(tokens[varIdx], exprs)
            elif tokens[i+1].type.name == TokenTypes.LPAREN.name:
                varIdx = i
                exprs, i = parseCommaSeparated(tokens, i+2, TokenTypes.RPAREN)
                result = VarParenExpr(tokens[varIdx], Exprs(exprs, tokens[varIdx+1]))
            elif tokens[i+1].type.name == TokenTypes.LSQUARE.name:
                varIdx = i
                exprs, i = parseCommaSeparated(tokens, i+2, TokenTypes.RSQUARE)
                result = ArrayExpr(VarExpr(tokens[varIdx]), Exprs(exprs, tokens[varIdx+1]), tokens[varIdx])
            else:
                result = VarExpr(tokens[i])
            expr = result
            expr = result
        case TokenTypes.VOID.name:
            expr = VoidExpr(tokens[i])
        case _:
            raise Exception(f"Unknown expression beginning with {tokens[i]}", tokens[i])
        
    temp = expr
    tempIdx = i
    go = True
    while go:
        match tokens[i+1].type.name:
            case TokenTypes.DOT.name:
                if tokens[i+2].type.name != TokenTypes.VARIABLE.name:
                    raise Exception(exceptionMsg("Expected variable after dot", tokens[i+2]))
                temp = DotExpr(temp, tokens[i+2])
                i += 2
            case TokenTypes.LSQUARE.name:
                sqrIdx = i
                exprs, i = parseCommaSeparated(tokens, i+2, TokenTypes.RSQUARE)
                temp = ArrayExpr(temp, Exprs(exprs, tokens[sqrIdx]), tokens[tempIdx])
            case _:
                go = False
    return temp, i

def parseUnaryOps(tokens: list[Token], leftI: int, rightI: int):
    if tokens[leftI].type.name in TokenTypes.left_brackets(): 
        parenLevel = 1
        idx = leftI
        while parenLevel != 0:
            idx += 1
            if tokens[idx].type.name in TokenTypes.left_brackets():
                parenLevel += 1
            elif tokens[idx].type in TokenTypes.right_brackets():
                parenLevel -= 1
        if idx == rightI:
            return parsePrefixOps(tokens, leftI+1, idx-1)
    if tokens[leftI].type.name == TokenTypes.OP.name and tokens[leftI].text in "!-":
        rexpr, rightI = parseUnaryOps(tokens, leftI+1, rightI)
        return UnopExpr(rexpr, tokens[leftI]), rightI 

    if tokens[leftI].type.name in (TokenTypes.ARRAY.name, TokenTypes.SUM.name, TokenTypes.IF.name):
        return parsePrefixOps(tokens, leftI, rightI)
        
    return parseExpr(tokens, leftI)

def parseMultOps(tokens: list[Token], leftI: int, rightI: int):
    parenLevel = 0
    fullParens = True
    opIdx = None
    for idx in range(rightI, leftI - 1, -1):
        if tokens[idx].type in TokenTypes.right_brackets():
            parenLevel += 1
            if parenLevel == 0 and idx != leftI:
                fullParens = False
        elif tokens[idx].type in TokenTypes.left_brackets():
            parenLevel -= 1
            if parenLevel == 0 and idx != leftI:
                fullParens = False
            if idx == leftI and parenLevel == 0 and fullParens and tokens[leftI].type.name == TokenTypes.LPAREN.name and tokens[rightI].type.name == TokenTypes.RPAREN.name:
                expr, idx = parsePrefixOps(tokens, leftI+1, rightI-1)
                return expr, idx+1
        elif tokens[idx].type.name == TokenTypes.OP.name and tokens[idx].text in "*/%" and parenLevel == 0:
            if opIdx == None:
                opIdx = idx
        elif tokens[idx].type.name in [TokenTypes.ARRAY.name, TokenTypes.SUM.name, TokenTypes.IF.name] and parenLevel == 0:
            opIdx = None

    if opIdx == None:
        return parseUnaryOps(tokens, leftI, rightI)
    lexpr, idx = parseAddOps(tokens, leftI, opIdx-1)
    if idx + 1 != opIdx:
        raise Exception(exceptionMsg(f"Expected {tokens[opIdx]} got {tokens[idx+1]}", tokens[idx+1]))
    rexpr, rightI = parseMultOps(tokens, opIdx+1, rightI)
    return BinopExpr(lexpr, rexpr, tokens[opIdx]), rightI

def parseAddOps(tokens: list[Token], leftI: int, rightI: int):
    parenLevel = 0
    fullParens = True
    opIdx = None
    for idx in range(rightI, leftI - 1, -1):
        if tokens[idx].type in TokenTypes.right_brackets():
            parenLevel += 1
            if parenLevel == 0 and idx != leftI:
                fullParens = False
        elif tokens[idx].type in TokenTypes.left_brackets():
            parenLevel -= 1
            if parenLevel == 0 and idx != leftI:
                fullParens = False
            if idx == leftI and parenLevel == 0 and fullParens and tokens[leftI].type.name == TokenTypes.LPAREN.name and tokens[rightI].type.name == TokenTypes.RPAREN.name:
                expr, idx = parsePrefixOps(tokens, leftI+1, rightI-1)
                return expr, idx+1
        elif tokens[idx].type.name == TokenTypes.OP.name and tokens[idx].text in "+-" and parenLevel == 0:
            if idx > leftI and tokens[idx-1].type.name != TokenTypes.OP.name:
                if opIdx == None:
                    opIdx = idx
        elif tokens[idx].type.name in [TokenTypes.ARRAY.name, TokenTypes.SUM.name, TokenTypes.IF.name] and parenLevel == 0:
            opIdx = None

    if opIdx == None:
        return parseMultOps(tokens, leftI, rightI)
    lexpr, idx = parseAddOps(tokens, leftI, opIdx-1)
    if idx + 1 != opIdx:
        raise Exception(exceptionMsg(f"Expected {tokens[opIdx]} got {tokens[idx+1]}", tokens[idx+1]))
    rexpr, rightI = parseMultOps(tokens, opIdx+1, rightI)
    return BinopExpr(lexpr, rexpr, tokens[opIdx]), rightI

def parseCompOps(tokens: list[Token], leftI: int, rightI: int):
    parenLevel = 0
    fullParens = True
    opIdx = None
    for idx in range(rightI, leftI - 1, -1):
        if tokens[idx].type in TokenTypes.right_brackets():
            parenLevel += 1
            if parenLevel == 0 and idx != leftI:
                fullParens = False
        elif tokens[idx].type in TokenTypes.left_brackets():
            parenLevel -= 1
            if parenLevel == 0 and idx != leftI:
                fullParens = False
            if idx == leftI and parenLevel == 0 and fullParens and tokens[leftI].type.name == TokenTypes.LPAREN.name and tokens[rightI].type.name == TokenTypes.RPAREN.name:
                expr, idx = parsePrefixOps(tokens, leftI+1, rightI-1)
                return expr, idx+1
        elif tokens[idx].type.name == TokenTypes.OP.name and tokens[idx].text in {">", "<", "<=", ">=", "==", "!="} and parenLevel == 0:
            if opIdx == None:
                opIdx = idx  
        elif tokens[idx].type.name in [TokenTypes.ARRAY.name, TokenTypes.SUM.name, TokenTypes.IF.name] and parenLevel == 0:
            opIdx = None

    if opIdx == None:        
        return parseAddOps(tokens, leftI, rightI)
    lexpr, idx = parseCompOps(tokens, leftI, opIdx-1)
    if idx + 1 != opIdx:
        raise Exception(exceptionMsg(f"Expected {tokens[opIdx]} got {tokens[idx+1]}", tokens[idx+1]))
    rexpr, rightI = parseAddOps(tokens, opIdx+1, rightI)
    return BinopExpr(lexpr, rexpr, tokens[opIdx]), rightI

# leftI and rightI are inclusive EVERYWHERE in ALL functions
def parseBoolOps(tokens: list[Token], leftI: int, rightI: int):
    parenLevel = 0
    fullParens = True
    opIdx = None
    for idx in range(rightI, leftI - 1, -1):
        if tokens[idx].type in TokenTypes.right_brackets():
            parenLevel += 1
            if parenLevel == 0 and idx != leftI:
                fullParens = False
        elif tokens[idx].type in TokenTypes.left_brackets():
            parenLevel -= 1
            if parenLevel == 0 and idx != leftI:
                fullParens = False
            if idx == leftI and parenLevel == 0 and fullParens and tokens[leftI].type.name == TokenTypes.LPAREN.name and tokens[rightI].type.name == TokenTypes.RPAREN.name:
                expr, idx = parsePrefixOps(tokens, leftI+1, rightI-1)
                return expr, idx+1
        elif tokens[idx].type.name == TokenTypes.OP.name and tokens[idx].text in {"&&", "||"} and parenLevel == 0:
            if opIdx == None:
                opIdx = idx
        elif tokens[idx].type.name in [TokenTypes.ARRAY.name, TokenTypes.SUM.name, TokenTypes.IF.name] and parenLevel == 0:
            opIdx = None
    
    if opIdx == None: 
        return parseCompOps(tokens, leftI, rightI)
    lexpr, idx = parseBoolOps(tokens, leftI, opIdx-1)
    if idx + 1 != opIdx:
        raise Exception(exceptionMsg(f"Expected {tokens[opIdx]} got {tokens[idx+1]}", tokens[idx+1]))
    rexpr, rightI = parseCompOps(tokens, opIdx+1, rightI)
    return BinopExpr(lexpr, rexpr, tokens[opIdx]), rightI

def parsePrefixOps(tokens: list[Token], leftI: int, rightI: int):
    if tokens[leftI].type.name == TokenTypes.LPAREN.name: 
        parenLevel = 1 
        idx = leftI
        while parenLevel != 0:
            idx += 1
            if idx >= len(tokens):
                print("oops")
            if tokens[idx].type.name == TokenTypes.LPAREN.name:
                parenLevel += 1
            elif tokens[idx].type.name == TokenTypes.RPAREN.name:
                parenLevel -= 1
            
        if idx == rightI:
            expr, idx = parsePrefixOps(tokens, leftI+1, idx-1)
            return expr, idx+1
    
    match tokens[leftI].type.name:
        case TokenTypes.ARRAY.name:
            if tokens[leftI+1].type.name != TokenTypes.LSQUARE.name:
                raise Exception(exceptionMsg("Expected LSquare after array keyword", tokens[leftI+1]))
            tIdx = leftI
            varList, exprList, leftI = arrayElements(tokens, leftI+2)
            expr, leftI = parsePrefixOps(tokens, leftI+1, rightI)
            return ArrayLoopExpr(varList, exprList, expr, tokens[tIdx]), leftI
        case TokenTypes.SUM.name:
            if tokens[leftI+1].type.name != TokenTypes.LSQUARE.name:
                raise Exception(exceptionMsg("Expected LSquare after array keyword", tokens[leftI+1]))
            tIdx = leftI
            varList, exprList, leftI = arrayElements(tokens, leftI+2)
            expr, leftI = parsePrefixOps(tokens, leftI+1, rightI)
            return SumLoopExpr(varList, exprList, expr, tokens[tIdx]), leftI
        case TokenTypes.IF.name:
            thenToken = findAnIfToken(tokens, leftI+1, TokenTypes.THEN)
            condExpr, leftI = parsePrefixOps(tokens, leftI+1, thenToken-1)
            if leftI + 1 != thenToken:
                raise Exception(exceptionMsg(f"Looking for then but found {tokens[leftI+1]}", tokens[leftI+1]))

            elseToken = findAnIfToken(tokens, leftI+1, TokenTypes.ELSE)
            thenExpr, leftI = parsePrefixOps(tokens, thenToken+1, elseToken-1)
            if leftI + 1 != elseToken:
                raise Exception(exceptionMsg(f"Looking for else but found {tokens[leftI+1]}", tokens[leftI+1]))
            
            elseExpr, leftI = parsePrefixOps(tokens, elseToken+1, rightI)
            return IfExpr(condExpr, thenExpr, elseExpr), leftI
        case _:
            return parseBoolOps(tokens, leftI, rightI)

def findAnIfToken(tokens: list[Token], i: int, type: TokenTypes):
    ifLevel = 0
    while i < len(tokens):
        if tokens[i].type == type and ifLevel == 0:
            return i
        elif tokens[i].type == TokenTypes.IF:
            ifLevel += 1
        elif tokens[i].type == TokenTypes.ELSE:
            ifLevel -= 1
        i += 1
    raise Exception(exceptionMsg(f"Expected {type.name}", tokens[i-1]))


def beginParseExpr(tokens: list[Token], i: int):
    return parsePrefixOps(tokens, i, findToken(tokens, i, TokenTypes.NEWLINE) - 1)

def parseLet(tokens: list[Token], i: int):
    lval, i = parseLValue(tokens, i)
    if tokens[i+1].type.name != TokenTypes.EQUALS.name:
        raise Exception(exceptionMsg("Expected equal sign", tokens[i+1]))
    temp, idx = beginParseExpr(tokens, i+2) #parsePrefixOps(tokens, i+2, findToken(tokens, i, TokenTypes.NEWLINE) - 1)
    expectNewline(tokens[idx + 1])
    return LetCmd(lval, temp), idx+1
        
def parseRead(tokens: list[Token], i: int):
    if tokens[i].type.name != TokenTypes.IMAGE.name:
        raise Exception(exceptionMsg("Expected 'image' keyword", tokens[i]))
    if tokens[i+1].type.name != TokenTypes.STRING.name:
        raise Exception(exceptionMsg("Expected filename as string", tokens[i+1]))
    strIdx = i+1
    if tokens[i+2].type.name != TokenTypes.TO.name:
        raise Exception(exceptionMsg("Expected 'to' keyword", tokens[i+2]))
    lval, i = parseLValue(tokens, i+3)

    return ReadCmd(tokens[strIdx], lval), i+1

def parseAssert(tokens: list[Token], i: int):
    expression, idx = beginParseExpr(tokens, i) # if it fails the same exceptions can be used
    if tokens[idx + 1].type.name != TokenTypes.COMMA.name:
        raise Exception(exceptionMsg("Expected a comma", tokens[idx + 1]))
    if tokens[idx + 2].type.name != TokenTypes.STRING.name:
        raise Exception(exceptionMsg("Expected a string", tokens[idx + 2]))
    return AssertCmd(expression, tokens[idx + 2]), idx + 2

def parseWrite(tokens: list[Token], i: int):
    if tokens[i].type.name != TokenTypes.IMAGE.name:
        raise Exception(exceptionMsg("Expected a image", tokens[i]))
    expr, i = beginParseExpr(tokens, i+1)

    if tokens[i+1].type.name != TokenTypes.TO.name:
        raise Exception(exceptionMsg("Expected a to", tokens[i+1]))
    if tokens[i+2].type.name != TokenTypes.STRING.name:
        raise Exception(exceptionMsg("Expected a string", tokens[i+2]))
    return WriteCmd(expr, tokens[i+2]), i+2

def prepareDims(tokens: list[Token], i: int, varIdx, expectedType, varType = None):
    dims, i = getDims(tokens, i)
    temp = None
    if varType == None:
        temp = ArrayType(expectedType(tokens[varIdx]), dims)
    else:
        temp = ArrayType(expectedType(varType, tokens[varIdx]), dims)
    while tokens[i+1].type.name == TokenTypes.LSQUARE.name:
        dims, i = getDims(tokens, i+2)
        temp = ArrayType(temp, dims)
    return temp, i

def getDims(tokens: list[Token], i: int): 
    dims = 1
    while tokens[i].type.name != TokenTypes.RSQUARE.name:
        if tokens[i].type.name != TokenTypes.COMMA.name:
            raise Exception(exceptionMsg("Expected a comma or right square bracket", tokens[i]))
        dims += 1
        i += 1
    return dims, i

def parseType(tokens: list[Token], i: int):
    match (tokens[i].type.name):
        case TokenTypes.INT.name:
            if tokens[i+1].type.name == TokenTypes.LSQUARE.name:
                type, i = prepareDims(tokens, i + 2, i, IntType)
                return type, i
            else:
                return IntType(tokens[i]), i
        case TokenTypes.FLOAT.name:
            if tokens[i+1].type.name == TokenTypes.LSQUARE.name:
                return prepareDims(tokens, i + 2, i, FloatType)
            else:
                return FloatType(tokens[i]), i
        case TokenTypes.BOOL.name:
            if tokens[i+1].type.name == TokenTypes.LSQUARE.name:
                return prepareDims(tokens, i + 2, i, BoolType)
            else:
                return BoolType(tokens[i]), i
        case TokenTypes.VARIABLE.name:    
            if tokens[i+1].type.name == TokenTypes.LSQUARE.name:
                return prepareDims(tokens, i + 2, i, VarType, "StructType")
            else:
                return VarType("StructType", tokens[i]), i
        case TokenTypes.VOID.name:
            if tokens[i+1].type.name == TokenTypes.LSQUARE.name:
                return prepareDims(tokens, i + 2, i, VoidType)
            else:
                return VoidType(tokens[i]), i
        case _:
            raise Exception(exceptionMsg("Expected valid type", tokens[i]))

def parseStruct(tokens: list[Token], i: int):
    nameIndex = i
    if tokens[i].type.name != TokenTypes.VARIABLE.name:
        raise Exception(exceptionMsg("Expected a variable", tokens[i]))

    if tokens[i+1].type.name != TokenTypes.LCURLY.name:
        raise Exception(exceptionMsg("Expected a lcurly", tokens[i+1]))
    if tokens[i+2].type.name != TokenTypes.NEWLINE.name:
        raise Exception(exceptionMsg("Expected a newline", tokens[i+2]))
    
    i += 3
    fields = []
    while tokens[i].type.name != TokenTypes.RCURLY.name:
        if tokens[i].type.name != TokenTypes.VARIABLE.name:
            raise Exception(exceptionMsg("Expected a variable", tokens[i]))
        if tokens[i+1].type.name != TokenTypes.COLON.name:
            raise Exception(exceptionMsg("Expected colon", tokens[i+1]))
        varIndex = i
        type, i = parseType(tokens, i+2)
        fields.append([tokens[varIndex], type])
        if tokens[i+1].type.name != TokenTypes.NEWLINE.name:
            print(tokens[i])
            print(tokens[i+1])
            raise Exception(exceptionMsg("Expected a newline", tokens[i+1]))
        i+=2
    
    return StructCmd(tokens[nameIndex], fields), i

def parseStmt(tokens: list[Token], i: int) -> tuple[ASTtype, int]:
    match tokens[i].type.name:
        case TokenTypes.LET.name:
            lval, i = parseLValue(tokens, i+1)
            if tokens[i+1].type.name != TokenTypes.EQUALS.name:
                raise Exception(exceptionMsg("Expected equals", tokens[i+1]))
            expr, i = beginParseExpr(tokens, i+2)
            return LetStmt(lval, expr), i
        
        case TokenTypes.ASSERT.name:
            cmd, idx = parseAssert(tokens, i+1)
            return AssertStmt(cmd.expr, cmd.message), idx
        
        case TokenTypes.RETURN.name:
            retIdx = i
            expr, i = beginParseExpr(tokens, i+1)
            return ReturnStmt(expr, tokens[retIdx]), i

def parseLValue(tokens: list[Token], i: int) -> tuple[ASTtype, int]:
    nameIdx = i
    if tokens[i].type.name != TokenTypes.VARIABLE.name:
        raise Exception(exceptionMsg("Expected variable", tokens[i]))
    if tokens[i+1].type.name != TokenTypes.LSQUARE.name:
        return LValueVar(tokens[i]), i
    
    arr, i = parseVarArr(tokens, i+2)
    temp = LValueArr(tokens[nameIdx], arr)
    while tokens[i+1] == TokenTypes.LSQUARE.name:
        temp, i = LValueArr(temp, parseVarArr(tokens, i+1))
    return temp, i

def parseVarArr(tokens: list[Token], i: int) -> tuple[ASTtype, int]:
    list = []
    while tokens[i].type.name != TokenTypes.RSQUARE.name:
        if tokens[i].type.name != TokenTypes.VARIABLE.name:
            raise Exception(exceptionMsg("Expected a variable", tokens[i]))
        list.append(tokens[i])
        if tokens[i+1].type.name == TokenTypes.RSQUARE.name:
            return list, i+1
        elif tokens[i+1].type.name != TokenTypes.COMMA.name:
            raise Exception(exceptionMsg("Expected a comma", tokens[i+1]))
        i += 2
    return list, i

def bindingArr(tokens: list[Token], i:int) -> tuple[list[Binding], int]:
    bindings = []
    if tokens[i].type.name == TokenTypes.RPAREN.name:
        return bindings, i  
    while tokens[i].type.name == TokenTypes.VARIABLE.name:
        val, i = parseLValue(tokens, i)
        if tokens[i+1].type.name != TokenTypes.COLON.name:
            raise Exception(exceptionMsg("Expected a colon", tokens[i+1]))
        type, i = parseType(tokens, i+2)
        bindings.append(LValBind(val, type))
        if tokens[i+1].type.name == TokenTypes.RPAREN.name:
            return bindings, i+1
        if tokens[i+1].type.name != TokenTypes.COMMA.name:
            raise Exception(exceptionMsg("Expected comma", tokens[i+1]))
        i += 2
    return bindings, i

def stmtArr(tokens: list[Token], i: int) -> tuple[list[Stmt], int]:
    stmts = []
    while tokens[i].type.name != TokenTypes.RCURLY.name:
        stmt, i = parseStmt(tokens, i)
        stmts.append(stmt)
        expectNewline(tokens[i+1])
        i += 2
    return stmts, i

def parseFn(tokens: list[Token], i: int) -> tuple[FnCmd, int]:
    nameIdx = i
    if tokens[i].type.name != TokenTypes.VARIABLE.name:
        raise Exception(exceptionMsg("Expected variable", tokens[i]))
    if tokens[i+1].type.name != TokenTypes.LPAREN.name:
        raise Exception(exceptionMsg("Expected left parenthesis", tokens[i+1]))
    bindings, i = bindingArr(tokens, i+2)

    if tokens[i+1].type.name != TokenTypes.COLON.name:
        print(tokens[i+1])
        raise Exception(exceptionMsg("Expected colon", tokens[i+1]))
    retType, i = parseType(tokens, i+2)

    if tokens[i+1].type.name != TokenTypes.LCURLY.name:
        raise Exception(exceptionMsg("Expected left curly bracket", tokens[i+1]))
    expectNewline(tokens[i+2])
    stmnts, i = stmtArr(tokens, i+3)
    expectNewline(tokens[i+1])

    return FnCmd(tokens[nameIdx], bindings, retType, stmnts), i+1

""" 
This function, and any function in this file should return the index of the last token "looked" at by the parser. 
"""
def parseOne(tokens: list[Token], i: int) -> tuple[ASTtype | None, int]:
    parsed = None
    match (tokens[i].type.name):     
        case TokenTypes.ASSERT.name:
            parsed, i = parseAssert(tokens, i+1)
        case TokenTypes.END_OF_FILE.name:
            pass
        case TokenTypes.FN.name:
            parsed, i = parseFn(tokens, i+1)
        case TokenTypes.LET.name:
            parsed, i = parseLet(tokens, i+1)
        case TokenTypes.PRINT.name:
            if tokens[i+1].type.name != TokenTypes.STRING.name:
                raise Exception(exceptionMsg("Expected a string", tokens[i+1]))
            parsed = PrintCmd(tokens[i+1])
            expectNewline(tokens[i+2])
            i += 2
        case TokenTypes.READ.name:
            parsed, i = parseRead(tokens, i+1)
        case TokenTypes.SHOW.name:
            expression, i = beginParseExpr(tokens, i+1)
            parsed = ShowCmd(expression)
            i += 1
        case TokenTypes.STRUCT.name:
            parsed, i = parseStruct(tokens, i+1)
        case TokenTypes.TIME.name:
            command, i = parseOne(tokens, i+1)
            if not isinstance(command, Cmd):
                raise Exception(exceptionMsg("Expected a command", tokens[i+1]))
            parsed = TimeCmd(command)
        case TokenTypes.WRITE.name:
            parsed, i = parseWrite(tokens, i+1)
            expectNewline(tokens[i+1])
        case TokenTypes.NEWLINE.name:
            pass # it's allowed to simply have a blank line
        case _:
            raise Exception(exceptionMsg("Not a recognized command", tokens[i]))
    return parsed, i
    
def parseLoop(tokens: list[Token]) -> list[ASTtype]:
    nodes = []
    i = 0
    while i < len(tokens):
        parsed, i = parseOne(tokens, i)
        if parsed is not None:
            nodes.append(parsed)
        i += 1
    return nodes
