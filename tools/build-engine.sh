#!/usr/bin/env bash
# Build the pinned Director-only baseline. No installed ScummVM is needed.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
source_dir="$root/build/director-source"
mkdir -p "$root/build"
# The lock file is data, not shell code.
repo="$(sed -n 's/^repository=//p' "$root/engine/source.lock")"
revision="$(sed -n 's/^commit=//p' "$root/engine/source.lock")"
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
if [[ ! -d "$source_dir/.git" ]]; then
    git init "$source_dir"
fi
cd "$source_dir"
git fetch --depth=1 "$repo" "$revision"
git checkout --detach FETCH_HEAD
test "$(git rev-parse HEAD)" = "$revision"
# Fix the dangling global backend pointer after normal shutdown. The pinned
# upstream source may still have static strings to destroy after OSystem::destroy.
shutdown_patch() {
    cat <<'PATCH'
diff --git a/common/system.cpp b/common/system.cpp
--- a/common/system.cpp
+++ b/common/system.cpp
@@ -128,6 +128,11 @@
 void OSystem::destroy() {
+	const bool activeSystem = (g_system == this);
 	_backendInitialized = false;
 	Common::String::releaseMemoryPoolMutex();
 	Common::releaseCJKTables();
 	delete this;
+	// Static strings may outlive the backend; do not recreate a mutex
+	// through a destroyed system.
+	if (activeSystem)
+		g_system = nullptr;
 }
PATCH
}
if shutdown_patch | git apply --check; then
    shutdown_patch | git apply
elif ! shutdown_patch | git apply --reverse --check; then
    echo "JOTOFix shutdown patch does not match pinned source" >&2
    exit 1
fi
# Native replacement for the French Jewels Message XObject.
message_patch() {
    cat <<'PATCH'
diff --git a/engines/director/lingo/lingo-object.cpp b/engines/director/lingo/lingo-object.cpp
--- a/engines/director/lingo/lingo-object.cpp
+++ b/engines/director/lingo/lingo-object.cpp
@@ -34,5 +34,6 @@
 #include "director/lingo/xlibs/a/aiff.h"
 #include "director/lingo/xlibs/a/applecdxobj.h"
 #include "director/lingo/xlibs/a/askuser.h"
+#include "director/lingo/xlibs/m/jewelsmessage.h"
 #include "director/lingo/xlibs/b/backdrop.h"
 #include "director/lingo/xlibs/b/barakeobj.h"
@@ -271,5 +272,6 @@
 	XLIBDEF(AiffXObj,			kXObj,			400),	// D4
 	XLIBDEF(AppleCDXObj,		kXObj,			300),	// D3
 	XLIBDEF(AskUser,			kXObj,			400),	// D4
+	XLIBDEF(JewelsMessage,		kXObj,			400),
 	XLIBDEF(AudioXtra,			kXtraObj,					500),	// D5
 	XLIBDEF(BackdropXObj,		kXObj,			400),	// D4
diff --git a/engines/director/module.mk b/engines/director/module.mk
--- a/engines/director/module.mk
+++ b/engines/director/module.mk
@@ -66,5 +66,6 @@
 	lingo/xlibs/a/aiff.o \
 	lingo/xlibs/a/applecdxobj.o \
 	lingo/xlibs/a/askuser.o \
+	lingo/xlibs/m/jewelsmessage.o \
 	lingo/xlibs/b/backdrop.o \
 	lingo/xlibs/b/barakeobj.o \
diff --git a/engines/director/lingo/xlibs/m/jewelsmessage.h b/engines/director/lingo/xlibs/m/jewelsmessage.h
new file mode 100644
--- /dev/null
+++ b/engines/director/lingo/xlibs/m/jewelsmessage.h
@@ -0,0 +1,40 @@
+/* ScummVM - Graphic Adventure Engine
+ *
+ * ScummVM is the legal property of its developers, whose names
+ * are too numerous to list here. Please refer to the COPYRIGHT
+ * file distributed with this source distribution.
+ *
+ * This program is free software: you can redistribute it and/or modify
+ * it under the terms of the GNU General Public License as published by
+ * the Free Software Foundation, either version 3 of the License, or
+ * (at your option) any later version.
+ *
+ * This program is distributed in the hope that it will be useful,
+ * but WITHOUT ANY WARRANTY; without even the implied warranty of
+ * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
+ * GNU General Public License for more details.
+ *
+ * You should have received a copy of the GNU General Public License
+ * along with this program.  If not, see <http://www.gnu.org/licenses/>.
+ *
+ */
+
+#ifndef DIRECTOR_LINGO_XLIBS_JEWELSMESSAGE_H
+#define DIRECTOR_LINGO_XLIBS_JEWELSMESSAGE_H
+
+namespace Director {
+class JewelsMessageObject : public Object<JewelsMessageObject> {
+public:
+	explicit JewelsMessageObject(ObjectType type);
+};
+
+namespace JewelsMessage {
+extern const XlibFileDesc fileNames[];
+void open(ObjectType type, const Common::Path &path);
+void close(ObjectType type);
+void m_new(int nargs);
+void m_dispose(int nargs);
+void m_yesOrNo(int nargs);
+}
+}
+#endif
diff --git a/engines/director/lingo/xlibs/m/jewelsmessage.cpp b/engines/director/lingo/xlibs/m/jewelsmessage.cpp
new file mode 100644
--- /dev/null
+++ b/engines/director/lingo/xlibs/m/jewelsmessage.cpp
@@ -0,0 +1,112 @@
+/* ScummVM - Graphic Adventure Engine
+ *
+ * ScummVM is the legal property of its developers, whose names
+ * are too numerous to list here. Please refer to the COPYRIGHT
+ * file distributed with this source distribution.
+ *
+ * This program is free software: you can redistribute it and/or modify
+ * it under the terms of the GNU General Public License as published by
+ * the Free Software Foundation, either version 3 of the License, or
+ * (at your option) any later version.
+ *
+ * This program is distributed in the hope that it will be useful,
+ * but WITHOUT ANY WARRANTY; without even the implied warranty of
+ * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
+ * GNU General Public License for more details.
+ *
+ * You should have received a copy of the GNU General Public License
+ * along with this program.  If not, see <http://www.gnu.org/licenses/>.
+ *
+ */
+
+#include "common/system.h"
+#include "director/types.h"
+#include "gui/message.h"
+#include "director/director.h"
+#include "director/lingo/lingo.h"
+#include "director/lingo/lingo-object.h"
+#include "director/lingo/xlibs/m/jewelsmessage.h"
+
+namespace Director {
+
+const XlibFileDesc JewelsMessage::fileNames[] = {
+	{ "Message", nullptr },
+	{ nullptr, nullptr }
+};
+
+static const MethodProto messageMethods[] = {
+	{ "new", JewelsMessage::m_new, 0, 0, 400 },
+	{ "dispose", JewelsMessage::m_dispose, 0, 0, 400 },
+	{ "yesorno", JewelsMessage::m_yesOrNo, 1, 1, 400 },
+	{ nullptr, nullptr, 0, 0, 0 }
+};
+
+JewelsMessageObject::JewelsMessageObject(ObjectType type) : Object<JewelsMessageObject>("Message") {
+	_objType = type;
+}
+
+void JewelsMessage::open(ObjectType type, const Common::Path &path) {
+	if (type != kXObj)
+		return;
+	JewelsMessageObject::initMethods(messageMethods);
+	g_lingo->exposeXObject("Message", new JewelsMessageObject(type));
+}
+
+void JewelsMessage::close(ObjectType type) {
+	if (type != kXObj)
+		return;
+	JewelsMessageObject::cleanupMethods();
+	g_lingo->_globalvars["Message"] = Datum();
+}
+
+void JewelsMessage::m_new(int nargs) {
+	g_lingo->dropStack(nargs);
+	g_lingo->push(g_lingo->_state->me);
+}
+
+void JewelsMessage::m_dispose(int nargs) {
+	g_lingo->dropStack(nargs);
+}
+
+// The French v2.00 resource 128 has two buttons, not a cancel choice.
+// Escape must not silently become a decision to discard the saved game.
+class JewelsSaveQuestion : public GUI::MessageDialog {
+public:
+	JewelsSaveQuestion() : GUI::MessageDialog(Common::String("Enregistrer la partie?"),
+		Common::String("OUI"), Common::String("NON")) {}
+	void handleKeyDown(Common::KeyState state) override {
+		if (state.keycode != Common::KEYCODE_ESCAPE)
+			GUI::MessageDialog::handleKeyDown(state);
+	}
+};
+
+void JewelsMessage::m_yesOrNo(int nargs) {
+	if (nargs != 1) {
+		g_lingo->dropStack(nargs);
+		g_lingo->lingoError("Message.mYesOrNo: expected one dialog ID");
+		g_lingo->pushVoid();
+		return;
+	}
+	Datum id = g_lingo->pop();
+	if (id.type != INT || id.u.i != 128 ||
+		Common::String(g_director->getGameId()) != "jewels1" ||
+		g_director->getLanguage() != Common::FR_FRA) {
+		g_lingo->lingoError("Message.mYesOrNo: unsupported dialog or game edition");
+		g_lingo->pushVoid();
+		return;
+	}
+	g_director->_wm->clearHandlingWidgets();
+	JewelsSaveQuestion dialog;
+	int result = dialog.runModal();
+	if (result != GUI::kMessageOK && result != GUI::kMessageAlt) {
+		g_lingo->lingoError("Message.mYesOrNo: dialog interrupted without a choice");
+		g_lingo->pushVoid();
+		return;
+	}
+	// The caller branches on truthiness: affirmative saves; negative does not.
+	const int answer = result == GUI::kMessageOK ? 1 : 0;
+	debug("Message.mYesOrNo: dialog=128 answer=%d", answer);
+	g_lingo->push(Datum(answer));
+}
+
+} // namespace Director
PATCH
}
if message_patch | git apply --check; then
    message_patch | git apply
elif ! message_patch | git apply --reverse --check; then
    echo "JOTOFix Message patch does not match pinned source" >&2
    exit 1
fi
# Development-only sound lookup diagnostics (no changes to resource selection).
sound_probe_patch() {
    cat <<'PATCH'
diff --git a/engines/director/sound.cpp b/engines/director/sound.cpp
--- a/engines/director/sound.cpp
+++ b/engines/director/sound.cpp
@@ -35,5 +35,6 @@
 
 #include "director/director.h"
-#include "director/movie.h"
+#include "director/movie.h"
+#include "director/cast.h"
 #include "director/sound.h"
 #include "director/window.h"
@@ -159,5 +160,13 @@
 }
 
-void DirectorSound::playCastMember(CastMemberID memberID, int soundChannel, bool forPuppet) {
+// Observe the cast table without loading resources or changing playback.
+static const char *soundCandidateType(Cast *cast, int member) {
+	if (!cast || !cast->_loadedCast || !cast->_loadedCast->contains(member))
+		return "missing";
+	CastMember *candidate = cast->_loadedCast->getVal(member);
+	return candidate ? castType2str(candidate->_type) : "missing";
+}
+
+void DirectorSound::playCastMember(CastMemberID memberID, int soundChannel, bool forPuppet) {
 	if (!assertChannel(soundChannel))
 		return;
@@ -186,5 +195,13 @@
 		}
 	} else {
-		CastMember *soundCast = _window->getCurrentMovie()->getCastMember(memberID);
+		Movie *movie = _window->getCurrentMovie();
+		CastMember *soundCast = movie->getCastMember(memberID);
+		if (!soundCast || soundCast->_type != kCastSound) {
+			debug(1, "JOTO sound lookup: movie=%s member=%d lib=%d channel=%d puppet=%d resolved=%s requested=%s shared=%s",
+				movie->getMacName().c_str(), memberID.member, memberID.castLib, soundChannel, (int)forPuppet,
+				soundCast ? castType2str(soundCast->_type) : "missing",
+				soundCandidateType(movie->getCast(memberID), memberID.member),
+				soundCandidateType(movie->getSharedCast(), memberID.member));
+		}
 		if (soundCast) {
 			if (soundCast->_type != kCastSound) {
PATCH
}
if sound_probe_patch | git apply --check; then
    sound_probe_patch | git apply
elif ! sound_probe_patch | git apply --reverse --check; then
    echo "JOTOFix sound probe patch does not match pinned source" >&2
    exit 1
fi
# Keep debug info in the executable itself (no unpackaged .dwo files).
# The configure probe will reject the deliberately disabled DWARF packer.
DWP=false ./configure --disable-all-engines --enable-engine-static=director \
    --disable-detection-full --enable-gif --disable-mikmod \
    --disable-cloud --disable-libcurl --disable-eventrecorder --disable-tts \
    --disable-mt32emu --disable-lua --disable-nuked-opl --disable-discord \
    --disable-sdlnet --enable-debug --enable-optimizations
case "$(uname -s)" in
    MINGW*|MSYS*|UCRT*) exe=JOTOFixEngine.exe ;;
    *) exe=JOTOFixEngine ;;
esac
make -j"${JOBS:-$(getconf _NPROCESSORS_ONLN)}" EXECUTABLE="$exe"
mkdir -p "$root/build/engine"
cp "$exe" "$root/build/engine/"
cp COPYING COPYRIGHT "$root/build/engine/"
# These upstream resources are required by the retained MacGUI and fallback UI.
mkdir -p "$root/build/engine/runtime-data"
cp dists/engine-data/classicmacfonts.dat dists/engine-data/macgui.dat \
   dists/engine-data/fonts.dat \
   gui/themes/translations.dat gui/themes/gui-icons.dat gui/themes/scummremastered.zip \
   "$root/build/engine/runtime-data/"
# Verify that the development executable still starts after packaging.
"$root/build/engine/$exe" --version
"$root/build/engine/$exe" --list-engines
