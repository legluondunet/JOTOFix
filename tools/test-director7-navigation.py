#!/usr/bin/env python3
"""Exercise the guarded runtime workaround with synthetic constants and bytecode."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

director = Path(sys.argv[1]) / "engines/director"
source = (director / "lingo/lingo-bytecode.cpp").read_text()
start = source.index("static bool isJewelsNavigationMove(")
end = source.index("\n}", start) + 2
helper = source[start:end]
assert "codeString(\"D3\");" in source[end:]
program = r'''
#include <cassert>
#include <cstdint>
#include <cstring>
#include <string>
#include <cctype>
#include <vector>
typedef uint8_t byte;
typedef uint16_t uint16;
typedef uint32_t uint32;
namespace Common {
struct String : std::string {
	using std::string::string;
	String(const std::string &s) : std::string(s) {}
	bool equalsIgnoreCase(const char *s) const {
		if (size() != std::strlen(s)) return false;
		for (size_t i = 0; i < size(); ++i)
			if (std::tolower((unsigned char)(*this)[i]) != std::tolower((unsigned char)s[i])) return false;
		return true;
	}
};
template<class T> using Array = std::vector<T>;
}
enum Type { STRING, INT };
struct Datum {
	Type type;
	struct { const Common::String *s; } u;
};
struct Engine {
	int ver = 700;
	const char *gameId = "jewels1";
	int getVersion() { return ver; }
	const char *getGameId() { return gameId; }
} engine, *g_director = &engine;
Common::String getFileName(const Common::String &path) {
	return path.substr(path.find_last_of("/\\:") + 1);
}
uint16 READ_BE_UINT16(const byte *p) {
	return (uint16(p[0]) << 8) | p[1];
}
''' + helper + r'''
int main() {
	Common::String from("D6"), oldTarget("D4"), other("A6"), corrected("D3");
	Common::Array<Datum> constants = {{STRING, {&from}}, {STRING, {&oldTarget}},
		{STRING, {&other}}, {STRING, {&corrected}}};
	byte code[824] = {};
	auto literal = [&](uint32 at, byte index) {
		code[at] = 0x84;
		code[at+1] = 0;
		code[at+2] = index*8;
	};
	literal(518, 0); literal(525, 1); literal(528, 2);
	code[521] = 0x0f; code[522] = 0x95; code[524] = 17;
	auto match = [&](const char *archive = "joto/PUZ07.DXR", const char *handler = "tellLegalMoves",
			uint32 length = 824, uint32 offset = 525) {
		return isJewelsNavigationMove(archive, handler, code, length, offset, constants);
	};
	assert(match());
	assert(!match("joto/puz08.dxr"));
	assert(!match("joto/notpuz07.dxr"));
	assert(!match("joto/puz07.dxr", "otherHandler"));
	assert(!match("joto/puz07.dxr", "tellLegalMoves", 530));
	assert(!match("joto/puz07.dxr", "tellLegalMoves", 824, 528));
	engine.ver = 400; assert(!match()); engine.ver = 700;
	engine.gameId = "other"; assert(!match()); engine.gameId = "jewels1";
	literal(525, 3); assert(!match()); literal(525, 1);
	literal(518, 3); assert(!match()); literal(518, 0);
	literal(528, 99); assert(!match()); literal(528, 2);
	code[527] = 9; assert(!match()); code[527] = 8;
	code[524] = 16; assert(!match()); code[524] = 17;
	constants[1].type = INT; assert(!match()); constants[1].type = STRING;
	assert(match());
	assert(*constants[1].u.s == "D4");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / ("navigation.exe" if os.name == "nt" else "navigation")
    subprocess.run([os.environ.get("CXX_FOR_BUILD", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-x", "c++", "-", "-o", str(target)], input=program, text=True, check=True)
    subprocess.run([str(target)], check=True)
print("Director 7 Navigation: guarded destination correction passed")
