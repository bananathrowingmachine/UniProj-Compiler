#!/usr/bin/env python3
from __future__ import annotations
from functools import cmp_to_key
import re
from classdefs import *
from parser import parseLoop
from typechecker import TypeChecker
from uglyCgenerator import uglyCgenerator
from asmGenerator import asmGenerator

def match(text: str, tokenType: TokenTypes, lineNum: int) -> list[Token]:
    matches = re.finditer(tokenType.value, text)
    output = []
    for match in matches:
        output.append(Token(tokenType, (lineNum, match.start()), (lineNum, match.end()), text[match.start():match.end()]))
    return output

def whitespaceFill(text: str, lineTokens: list[Token]) -> str:
    for token in lineTokens:
        num_spaces = token.endPos[1] - token.startPos[1]
        text = text[:token.startPos[1]] + " " * num_spaces + text[token.endPos[1]:]
    return text

def noBackSlash(line: str) -> bool:
    m = re.match(r'.*\\\n', line)
    bad = re.match(r'.*\\.*', line)
    if m != None and '\n' in line[-1]: # still need to fail when no newline after \
        return False
    elif m == None and bad != None:
        raise Exception()
    return True

def unclosedComment(line: str) -> bool:
    match = re.match(r'[ -~]*/\*[ -~]*', line)
    closed = re.match(r'.*/\*[ -~]*\*/.*', line)
    if match != None and closed == None:
        return True
    if closed and match is not None:
        num_spaces = closed.end() - closed.start()
        line = line[:match.start()] + " " * num_spaces + line[closed.end():]
    return False

def compare(tokenA: Token, tokenB: Token):
    return tokenA.startPos[1] - tokenB.startPos[1]    


def lexer() -> None|list[Token]:
    import sys
    try:
        lines = list(open(sys.argv[1]).readlines())
    except:
        return None
    
    tokens: list[Token] = []
    needNewline = False
    inComment = False
    for index, line in enumerate(lines):
        if inComment:
            m = re.match(r'[ -~]*\*/', line)
            if len(line.strip()) == 0:
                continue
            elif m != None:
                inComment = False
                line = re.sub(r'\*/', '  ', line)
                line = ' ' * (m.end()-m.start()) + line[m.end():]
            else:
                continue
        else:
            multi = re.search(r'/\*', line)
            single = re.search(r'//', line)
            if multi and single:
                if multi.start() < single.start():
                    if unclosedComment(line):
                        inComment = True
                        continue
                else:
                    line = re.sub(r'//[ -~]*', '', line)
                    needNewline = True
            elif multi:
                if unclosedComment(line):
                    inComment = True
                    continue
            elif single:
                line = re.sub(r'//[ -~]*', '', line)
                needNewline = True
                # if index == len(lines) - 1:
                #     return None

        if re.search(r'"[\x00-\x1f\x7f"]+"', line): return None
        line = re.sub(r'/\*[ -~]*\*/', '', line)
        line = re.sub(r'//[ -~]*', '', line)
        lineTokens: list[Token] = []
        for tokenType in [TokenTypes.STRING]:
            vars = match(line, tokenType, index)
            lineTokens.extend(vars)
            line = whitespaceFill(line, vars)
        
        for tokenType in TokenTypes.standard_types():
            lineTokens.extend(match(line, tokenType, index))

        line = whitespaceFill(line, lineTokens)
        for tokenType in [TokenTypes.VARIABLE, TokenTypes.FLOATVAL, TokenTypes.INTVAL, TokenTypes.DOT, TokenTypes.EQUALS]:
            vars = match(line, tokenType, index)
            lineTokens.extend(vars)
            line = whitespaceFill(line, vars)
        
        tokens.extend(sorted(lineTokens, key=cmp_to_key(compare)))
        if noBackSlash(line) and bool(re.search(r'[ -~]*\n[ -~]*', line)) and (len(tokens) == 0 or tokens[-1].type != TokenTypes.NEWLINE):
            tokens.append(Token(TokenTypes.NEWLINE, (index, len(line)-1), (index, len(line)), None))
        if bool(re.search(r'[ -~]*\n[ -~]*', line)):
            needNewline = False

        
        line = re.sub('\n', '', line)
        line = re.sub(r'\\', '', line)
        if (not line.isspace()) and len(line) > 0:
            return None
        

    if inComment or needNewline:
        return None
    tokens.append(Token(TokenTypes.END_OF_FILE, (len(lines), 0), (len(lines), 1), None))

    return tokens

# ================================================================================================================================================
# lexer/main devide
# ================================================================================================================================================

if __name__ == "__main__":
    import sys
    tokens = None
    try:
        tokens = lexer()
    except Exception as e:
        print("Compilation failed:", e)
    if tokens is None:
        print("Compilation failed")
        sys.exit(1)
    if len(sys.argv) > 2 and sys.argv[2] == '-l':
        for victim in tokens:
            if victim.text is None:
                print(f'{victim.type.name}')
            else: 
                print(f'{victim.type.name} \'{victim.text}\'')
        print("Compilation succeeded: lexical analysis complete")
        sys.exit(0)

    try:
        parsed = parseLoop(tokens)
    except Exception as e:
        print("Compilation failed:", e)
        sys.exit(1)
    if parsed is None:
        print("Compilation failed")
        sys.exit(1)

    if len(sys.argv) > 2 and sys.argv[2] == '-p':
        for parse in parsed:
            print(parse)
        print("Compilation succeeded: parsing complete")
        sys.exit(0)

    try:
        typechecked, env = TypeChecker.typeChecker(parsed)
    except Exception as e:
        print("Compilation failed:", e)
        sys.exit(1)
    if typechecked is None:
        print("Compilation failed")
        sys.exit(1)
    if len(sys.argv) > 2 and sys.argv[2] == '-t':
        for victim in typechecked:
            print(victim)
        print("Compilation succeeded: type analysis complete")
        sys.exit(0)

    if len(sys.argv) > 2 and sys.argv[2] == '-i':
        structCode, cCode = uglyCgenerator.toUglyC(typechecked, env)
        print("""#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include "rt/runtime.h"\n
typedef struct { } void_t;""")
        # print structs
        for struct in structCode:
            for victim in struct:
                print(victim)
            print("")
        # print functions
        for func in cCode:
            for victim in func:
                print(victim)
        print("Compilation succeeded: compilation complete")
        sys.exit(0)

    optimize = 0
    if "-O1" in sys.argv[2] or (len(sys.argv) > 3 and "-O1" in sys.argv[3]):
        optimize = 1
        # print("!!!!!!!!!!!")
        # print(sys.argv)
    elif "-O3" in sys.argv[2] or (len(sys.argv) > 3 and "-O3" in sys.argv[3]):
        optimize = 3

    try:
        dataLines, funcLines, mainLines = asmGenerator.toASM(typechecked, optimize)
    except Exception as e:
        print("Compilation failed:", e)
        sys.exit(1)
    if len(sys.argv) > 2 and '-s' in sys.argv[2]:
        print("""global jpl_main
global _jpl_main
extern _fail_assertion
extern _jpl_alloc
extern _get_time
extern _show
extern _print
extern _print_time
extern _read_image
extern _write_image
extern _fmod
extern _sqrt
extern _exp
extern _sin
extern _cos
extern _tan
extern _asin
extern _acos
extern _atan
extern _log
extern _pow
extern _atan2
extern _to_int
extern _to_float
""")
        # print data section
        for line in dataLines:
            print(line)
        print()
        # print everything else
        print("section .text")
        for line in funcLines:
            print(line)
        for line in mainLines:
            print(line)
        print("Compilation succeeded: assembly complete")
        exit(0)

    print("Compilation succeeded: compilation complete")
    sys.exit(0)
        