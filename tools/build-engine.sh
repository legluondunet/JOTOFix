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
# Keep source and unified patch contexts in LF form on Windows as well.
git config --local core.autocrlf false
git config --local core.eol lf
git fetch --depth=1 "$repo" "$revision"
git checkout --detach FETCH_HEAD
test "$(git rev-parse HEAD)" = "$revision"
# Optional JOTOFix font reduction. Restore the pinned original first, so
# disabling this experiment also works when reusing an existing build tree.
git restore --source="$revision" --worktree -- dists/engine-data/fonts.dat
case "${JOTOFIX_TRIM_RUNTIME_FONTS:-0}" in
    0) ;;
    1)
        python3 "$root/tools/test-trim-runtime-fonts.py"
        python3 "$root/tools/trim-runtime-fonts.py" dists/engine-data/fonts.dat
        ;;
    *) echo "Invalid JOTOFIX_TRIM_RUNTIME_FONTS value" >&2; exit 1 ;;
esac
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
# Keep shared audio channels but resolve cast members in the issuing movie.
sound_context_patch() {
    cat <<'PATCH'
diff --git a/engines/director/sound.h b/engines/director/sound.h
--- a/engines/director/sound.h
+++ b/engines/director/sound.h
@@ -38,7 +38,9 @@
 
 namespace Director {
 
-class AudioDecoder;
+class AudioDecoder;
+class Window;
+class Movie;
 
 struct FadeParams {
 	int startVol;
@@ -150,7 +152,12 @@
 
 	// a non-zero sound ID if the channel is a puppet. i.e. it's controlled by lingo
 	SoundID puppet;
-	bool newPuppet;
+	bool newPuppet;
+	// The stage owns the channels; member numbers belong to the issuing movie.
+	Window *puppetWindow = nullptr;
+	Movie *puppetMovie = nullptr;
+	Window *castWindow = nullptr;
+	Movie *castMovie = nullptr;
 
 	// this indicate whether the sound is playing across the movie. Because the cast name may be the same while the actual sounds are changing.
 	// And we will override the sound when ever the sound is changing. thus we use a flag to indicate whether the movie is changed.
@@ -191,14 +198,15 @@
 	void playFile(Common::String filename, int soundChannel);
 	void playMCI(Audio::AudioStream &stream, uint32 from, uint32 to);
 	void playStream(Audio::AudioStream &stream, int soundChannel);
-	void playSound(SoundID soundId, int soundChannel, bool forPuppet = false);
+	void playSound(SoundID soundId, int soundChannel, bool forPuppet = false, Window *sourceWindow = nullptr);
-	void playCastMember(CastMemberID memberID, int soundChannel, bool forPuppet = false);
+	void playCastMember(CastMemberID memberID, int soundChannel, bool forPuppet = false, Window *sourceWindow = nullptr);
 	void playExternalSound(uint16 menu, uint16 submenu, int soundChannel);
 	void playFPlaySound(const Common::Array<Common::String> &fplayList);
 	void playFPlaySound();
 	void setSoundEnabled(bool enabled);
 	void systemBeep();
-	void changingMovie();
+	void changingMovie();
+	void forgetCastSource(Window *sourceWindow);
 
 	void loadSampleSounds(uint type);
 	void unloadSampleSounds();
diff --git a/engines/director/sound.cpp b/engines/director/sound.cpp
--- a/engines/director/sound.cpp
+++ b/engines/director/sound.cpp
@@ -34,7 +34,8 @@
 #include "audio/decoders/aiff.h"
 
 #include "director/director.h"
-#include "director/movie.h"
+#include "director/movie.h"
+#include "director/cast.h"
 #include "director/sound.h"
 #include "director/window.h"
 #include "director/castmember/sound.h"
@@ -147,10 +148,17 @@
 	_channels[soundChannel]->fromLastMovie = false;
 }
 
-void DirectorSound::playSound(SoundID soundID, int soundChannel, bool forPuppet) {
+// The pointers identify a movie that is still owned by a registered window.
+static Movie *liveSoundMovie(Window *window, Movie *movie) {
+	if (!window || !movie || !g_director->isWindowRegistered(window) || window->getCurrentMovie() != movie)
+		return nullptr;
+	return movie;
+}
+
+void DirectorSound::playSound(SoundID soundID, int soundChannel, bool forPuppet, Window *sourceWindow) {
 	switch (soundID.type) {
 	case kSoundCast:
-		playCastMember(CastMemberID(soundID.u.cast.member, soundID.u.cast.castLib), soundChannel, forPuppet);
+		playCastMember(CastMemberID(soundID.u.cast.member, soundID.u.cast.castLib), soundChannel, forPuppet, sourceWindow);
 		break;
 	case kSoundExternal:
 		playExternalSound(soundID.u.external.menu, soundID.u.external.submenu, soundChannel);
@@ -158,7 +166,15 @@
 	}
 }
 
-void DirectorSound::playCastMember(CastMemberID memberID, int soundChannel, bool forPuppet) {
+// Look at the cast table without loading a second resource for diagnostics.
+static const char *soundCandidateType(Cast *cast, int member) {
+	if (!cast || !cast->_loadedCast || !cast->_loadedCast->contains(member))
+		return "missing";
+	CastMember *candidate = cast->_loadedCast->getVal(member);
+	return candidate ? castType2str(candidate->_type) : "missing";
+}
+
+void DirectorSound::playCastMember(CastMemberID memberID, int soundChannel, bool forPuppet, Window *sourceWindow) {
 	if (!assertChannel(soundChannel))
 		return;
 
@@ -185,7 +201,18 @@
 			setLastPlayedSound(soundChannel, SoundID(), false);
 		}
 	} else {
-		CastMember *soundCast = _window->getCurrentMovie()->getCastMember(memberID);
+		Window *origin = sourceWindow ? sourceWindow : _window;
+		Movie *movie = origin->getCurrentMovie();
+		if (!movie)
+			return;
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
 				warning("DirectorSound::playCastMember: attempted to play a non-SoundCastMember %s", memberID.asString().c_str());
@@ -195,7 +222,8 @@
 
 				// For a non-puppet sound, if the sound is the same ID as the last
 				// played, do nothing.
-				if (!forPuppet && isLastPlayedSound(soundChannel, memberID))
+				if (!forPuppet && _channels[soundChannel]->castWindow == origin &&
+					_channels[soundChannel]->castMovie == movie && isLastPlayedSound(soundChannel, memberID))
 					return;
 
 				if (!forPuppet && looping) {
@@ -225,7 +253,11 @@
 					_channels[soundChannel]->loopPtr = nullptr;
 				playStream(*as, soundChannel);
 				debugC(5, kDebugSound, "DirectorSound::playCastMember(): playing cast ID %s, channel %d, looping %d, stopOnZero %d, forPuppet %d, volume %d", memberID.asString().c_str(), soundChannel, looping, stopOnZero, forPuppet, _channels[soundChannel]->volume);
-				setLastPlayedSound(soundChannel, memberID, stopOnZero);
+				setLastPlayedSound(soundChannel, memberID, stopOnZero);
+				_channels[soundChannel]->castWindow = origin;
+				_channels[soundChannel]->castMovie = movie;
+				debug(1, "JOTO sound playback: movie=%s member=%d lib=%d channel=%d puppet=%d",
+					movie->getMacName().c_str(), memberID.member, memberID.castLib, soundChannel, (int)forPuppet);
 			}
 		} else {
 			warning("DirectorSound::playCastMember: couldn't find %s", memberID.asString().c_str());
@@ -498,7 +530,8 @@
 			const SoundID &lastPlayedSound = it._value->lastPlayedSound;
 			if (lastPlayedSound.type == kSoundCast) {
 				CastMemberID memberID(lastPlayedSound.u.cast.member, lastPlayedSound.u.cast.castLib);
-				CastMember *soundCast = _window->getCurrentMovie()->getCastMember(memberID);
+				Movie *movie = liveSoundMovie(it._value->castWindow, it._value->castMovie);
+				CastMember *soundCast = movie ? movie->getCastMember(memberID) : nullptr;
 				if (soundCast && soundCast->_type == kCastSound && static_cast<SoundCastMember *>(soundCast)->_looping) {
 					_mixer->loopChannel(it._value->handle);
 				}
@@ -511,7 +544,24 @@
 	unloadSampleSounds(); // TODO: we can possibly keep this between movies
 }
 
-void DirectorSound::setLastPlayedSound(int soundChannel, SoundID soundId, bool stopOnZero) {
+void DirectorSound::forgetCastSource(Window *sourceWindow) {
+	for (auto &it : _channels) {
+		SoundChannel *channel = it._value;
+		if (channel->puppetWindow == sourceWindow)
+			disablePuppetSound(it._key);
+		if (channel->castWindow == sourceWindow) {
+			channel->castWindow = nullptr;
+			channel->castMovie = nullptr;
+			channel->fromLastMovie = true;
+			channel->movieChanged = true;
+		}
+	}
+}
+
+void DirectorSound::setLastPlayedSound(int soundChannel, SoundID soundId, bool stopOnZero) {
+	_channels[soundChannel]->castWindow = nullptr;
+	_channels[soundChannel]->castMovie = nullptr;
+	_channels[soundChannel]->lastCuePointIndex = -1;
 	_channels[soundChannel]->lastPlayedSound = soundId;
 	_channels[soundChannel]->stopOnZero = stopOnZero;
 	_channels[soundChannel]->movieChanged = false;
@@ -585,7 +635,12 @@
 	} else {
 		// soundId is non-zero, set the puppet sound value to that.
 		_channels[soundChannel]->newPuppet = true;
-		_channels[soundChannel]->puppet = soundId;
+		_channels[soundChannel]->puppet = soundId;
+		Window *origin = g_director->getCurrentWindow();
+		if (!origin)
+			origin = _window;
+		_channels[soundChannel]->puppetWindow = origin;
+		_channels[soundChannel]->puppetMovie = origin->getCurrentMovie();
 		_channels[soundChannel]->stopOnZero = true;
 	}
 }
@@ -594,7 +649,10 @@
 	if (!assertChannel(soundChannel))
 		return;
 
-	_channels[soundChannel]->puppet = SoundID();
+	_channels[soundChannel]->puppet = SoundID();
+	_channels[soundChannel]->newPuppet = false;
+	_channels[soundChannel]->puppetWindow = nullptr;
+	_channels[soundChannel]->puppetMovie = nullptr;
 }
 
 void DirectorSound::playPuppetSound(int soundChannel) {
@@ -608,7 +666,13 @@
 	debugC(5, kDebugSound, "DirectorSound::playPuppetSound(): playing on channel %d", soundChannel);
 
 	_channels[soundChannel]->newPuppet = false;
-	playSound(_channels[soundChannel]->puppet, soundChannel, true);
+	SoundChannel *channel = _channels[soundChannel];
+	if (channel->puppet.type == kSoundCast && !liveSoundMovie(channel->puppetWindow, channel->puppetMovie)) {
+		debug(1, "JOTO sound lookup: queued sound source no longer active, channel=%d", soundChannel);
+		disablePuppetSound(soundChannel);
+		return;
+	}
+	playSound(channel->puppet, soundChannel, true, channel->puppetWindow);
 }
 
 void DirectorSound::playFPlaySound() {
@@ -761,10 +825,13 @@
 		const SoundID &lastPlayedSound = channel->lastPlayedSound;
 		if (lastPlayedSound.type == kSoundCast) {
 			CastMemberID memberID(lastPlayedSound.u.cast.member, lastPlayedSound.u.cast.castLib);
-			SoundCastMember *soundCast = (SoundCastMember *)_window->getCurrentMovie()->getCastMember(memberID);
-
-			if (!soundCast)
-				continue;
+			Movie *movie = liveSoundMovie(channel->castWindow, channel->castMovie);
+			if (!movie)
+				continue;
+			CastMember *member = movie->getCastMember(memberID);
+			if (!member || member->_type != kCastSound)
+				continue;
+			SoundCastMember *soundCast = static_cast<SoundCastMember *>(member);
 
 			if (soundCast->_cuePoints.empty())
 				continue;
@@ -782,7 +849,7 @@
 
 				debugC(5, kDebugSound, "DirectorSound::processCuePoints(): cue point %d reached on channel %d", cuePoint, it._key);
 
-				_window->getCurrentMovie()->processEvent(kEventCuePassed, i);
+				movie->processEvent(kEventCuePassed, i);
 
 				channel->lastCuePointIndex = i;
 			}
diff --git a/engines/director/score.cpp b/engines/director/score.cpp
--- a/engines/director/score.cpp
+++ b/engines/director/score.cpp
@@ -1878,7 +1878,7 @@
 		if (_currentFrame->_mainChannels.soundType1 >= kMinSampledMenu && _currentFrame->_mainChannels.soundType1 <= kMaxSampledMenu) {
 			sound->playExternalSound(_currentFrame->_mainChannels.soundType1, _currentFrame->_mainChannels.sound1.member, 1);
 		} else {
-			sound->playCastMember(sound1, 1);
+			sound->playCastMember(sound1, 1, false, _window);
 		}
 	}
 
@@ -1888,7 +1888,7 @@
 		if (_currentFrame->_mainChannels.soundType2 >= kMinSampledMenu && _currentFrame->_mainChannels.soundType2 <= kMaxSampledMenu) {
 			sound->playExternalSound(_currentFrame->_mainChannels.soundType2, _currentFrame->_mainChannels.sound2.member, 2);
 		} else {
-			sound->playCastMember(sound2, 2);
+			sound->playCastMember(sound2, 2, false, _window);
 		}
 	}
 
diff --git a/engines/director/window.cpp b/engines/director/window.cpp
--- a/engines/director/window.cpp
+++ b/engines/director/window.cpp
@@ -638,8 +638,9 @@
 	if (_currentMovie) {
 		debug(0, "@@@@   Unloading movie '%s' in '%s'", utf8ToPrintable(_currentMovie->getMacName()).c_str(), _currentPath.c_str());
 
-		delete _currentMovie;
-		_currentMovie = nullptr;
+		getSoundManager()->forgetCastSource(this);
+		delete _currentMovie;
+		_currentMovie = nullptr;
 	}
 
 	Common::SharedPtr<Archive> mov = g_director->openArchive(archivePath);
diff --git a/engines/director/director.cpp b/engines/director/director.cpp
--- a/engines/director/director.cpp
+++ b/engines/director/director.cpp
@@ -221,8 +221,9 @@
 			return;
 	}
 	window->setVisible(false, true);
-	window->getSoundManager()->stopSound();
-	_windowsToForget.push_back(window);
+	window->getSoundManager()->stopSound();
+	window->getSoundManager()->forgetCastSource(window);
+	_windowsToForget.push_back(window);
 }
 
 bool DirectorEngine::isWindowRegistered(Window *window) const {
PATCH
}
if sound_context_patch | git apply --check; then
    sound_context_patch | git apply
elif ! sound_context_patch | git apply --reverse --check; then
    echo "JOTOFix sound context patch does not match pinned source" >&2
    exit 1
fi
# SDL3 mixer input is signed 16-bit mono/stereo, independent of the hardware
# device's sample format and channel layout. Let SDL perform the conversion.
python3 - <<'PYAUDIO'
from pathlib import Path
p = Path("backends/mixer/sdl/sdl-mixer.cpp")
s = p.read_text()
if "JOTO audio driver=" not in s:
    def replace(old, new):
        global s
        assert s.count(old) == 1, old
        s = s.replace(old, new)
    replace('\tSDL_GetAudioDeviceFormat(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &_obtained, &desiredSamples);', '''	// Keep the mixer/stream input format fixed; the hardware may be float
	// or multichannel (common for Windows WASAPI).
	SDL_AudioSpec hardware = {};
	if (!SDL_GetAudioDeviceFormat(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &hardware, &desiredSamples)) {
		warning("JOTO audio device format query failed: %s", SDL_GetError());
		desiredSamples = 1024;
	}
	if (desiredSamples <= 0)
		desiredSamples = 1024;
	_obtained = desired;
	warning("JOTO audio driver=%s mixer_format=0x%x mixer_rate=%d mixer_channels=%d device_format=0x%x device_rate=%d device_channels=%d buffer=%d",
		sdlDriverName ? sdlDriverName : "none", (unsigned)_obtained.format,
		_obtained.freq, _obtained.channels, (unsigned)hardware.format,
		hardware.freq, hardware.channels, desiredSamples);''')
    replace('''	_isAudioOpen = true;
	_obtained = desired;''', '''	_obtained = desired;''')
    replace('''	_stream = SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &_obtained, sdlCallback, this);
	if (_stream)
		SDL_ResumeAudioDevice(SDL_GetAudioStreamDevice(_stream));''', '''	_stream = SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &_obtained, sdlCallback, this);
	if (!_stream) {
		warning("JOTO audio stream open failed: %s", SDL_GetError());
		_mixer->setReady(false);
		return;
	}
	_isAudioOpen = SDL_ResumeAudioDevice(SDL_GetAudioStreamDevice(_stream));
	if (!_isAudioOpen) {
		warning("JOTO audio resume failed: %s", SDL_GetError());
		_mixer->setReady(false);
		SDL_DestroyAudioStream(_stream);
		_stream = nullptr;
		return;
	}
	warning("JOTO audio stream started");''')
    # SDL_OpenAudioDeviceStream owns its logical device; destroying the stream
    # closes it, so do not close the device separately.
    s = s.replace('\tSDL_CloseAudioDevice(SDL_GetAudioStreamDevice(_stream));\n\tSDL_DestroyAudioStream(_stream);', '\tif (_stream) {\n\t\tSDL_DestroyAudioStream(_stream);\n\t\t_stream = nullptr;\n\t}')
    replace('''	if (SDL_ResumeAudioDevice(SDL_GetAudioStreamDevice(_stream)))
		return -1;''', '''	if (!SDL_ResumeAudioDevice(SDL_GetAudioStreamDevice(_stream))) {
		warning("JOTO audio resume failed: %s", SDL_GetError());
		SDL_DestroyAudioStream(_stream);
		_stream = nullptr;
		return -1;
	}''')
    p.write_text(s)
PYAUDIO
# Record the movie and script stack directly before the count type check.
# TYPECHECK3 warns and returns, without invoking Lingo::lingoError.
# Diagnostic only: preserve the original error and script behavior.
python3 - <<'PYLINGO'
from pathlib import Path
p = Path("engines/director/lingo/lingo-builtins.cpp")
s = p.read_text()
start = s.index("void LB::b_count(int nargs) {")
end = s.index("\nvoid LB::b_deleteAt(", start)
body = s[start:end]
old = "\tdefault:\n\t\tTYPECHECK3(list, ARRAY, PARRAY, OBJECT);"
new = """	default:
		if (list.type == INT)
			warning("JOTO count invalid integer=%d", list.u.i);
		{
			Movie *movie = g_director->getCurrentMovie();
			warning("JOTO count movie=%s", movie && movie->getArchive()
				? movie->getArchive()->getPathName().toString(Common::Path::kNativeSeparator).c_str()
				: "<none>");
			warning("JOTO count trace: %s", g_lingo->formatCallStack(g_lingo->_state->pc).c_str());
		}
		TYPECHECK3(list, ARRAY, PARRAY, OBJECT);"""
if "JOTO count trace" not in body:
    assert body.count(old) == 1
    s = s[:start] + body.replace(old, new) + s[end:]
    p.write_text(s)
PYLINGO
# Trace the transition between NAVLOAD and NAVIGATE without changing Lingo
# semantics or allowing a missing handler to run in the wrong movie.
python3 - <<'PYNAV'
from pathlib import Path
p = Path("engines/director/lingo/lingo.cpp")
s = p.read_text()
a = s.index("Symbol Lingo::getHandler(")
b = s.index("\nvoid LingoArchive::patchCode(", a)
body = s[a:b]
old = "\tsym.type = VOIDSYM;"
new = """	if (name.equalsIgnoreCase("initNavigation")) {
		Movie *movie = g_director->getCurrentMovie();
		if (movie) {
			Window *window = movie->getWindow();
			Score *score = movie->getScore();
			warning("JOTO nav missing initNavigation: %s", movie->formatMovieInfo().c_str());
			if (window && score)
				warning("JOTO nav missing frame=%u next_frame=%d frozen=%u recursion=%u pending_movie=%d play_state=%d",
					(unsigned)score->getCurrentFrameNum(), score->getNextFrame(),
					(unsigned)window->frozenLingoStateCount(), (unsigned)window->frozenLingoRecursionCount(),
					!window->_nextMovie.movie.empty(), (int)score->_playState);
		}
	}
	sym.type = VOIDSYM;"""
if "JOTO nav missing" not in body:
    assert body.count(old) == 1
    s = s[:a] + body.replace(old, new) + s[b:]
    p.write_text(s)
p = Path("engines/director/score.cpp")
s = p.read_text()
old = """	// Stage has been set up, run the StartMovie script
	if (_haveInteractivity && _version >= kFileVer300)
		_movie->processEvent(kEventStartMovie);"""
new = """	// Stage has been set up, run the StartMovie script
	if (_haveInteractivity && _version >= kFileVer300) {
		const Common::String moviePath = _movie->getArchive()->getPathName().toString(Common::Path::kNativeSeparator);
		const bool traceNavigation = moviePath.hasSuffixIgnoreCase("navload.dxr") || moviePath.hasSuffixIgnoreCase("navigate.dxr");
		if (traceNavigation)
			warning("JOTO nav startMovie begin movie=%s frame=%u frozen=%u pending_movie=%d", moviePath.c_str(),
				(unsigned)_curFrameNumber, (unsigned)_window->frozenLingoStateCount(), !_window->_nextMovie.movie.empty());
		_movie->processEvent(kEventStartMovie);
		if (traceNavigation)
			warning("JOTO nav startMovie dispatch returned movie=%s", moviePath.c_str());
	}"""
if "JOTO nav startMovie begin" not in s:
    assert s.count(old) == 1
    s = s.replace(old, new)
    p.write_text(s)
PYNAV
# Director event handling fixes, validated in Linux builds 39 and 40.
# Apply to every platform without game-specific checks or diagnostic traces.
for patch in "$root/engine/patches/0001-director-defer-reentrant-input.patch" \
             "$root/engine/patches/0002-director-sync-event-window-state.patch"; do
    # A Windows checkout may have converted an external patch to CRLF.
    if sed 's/\r$//' "$patch" | git apply --check; then
        sed 's/\r$//' "$patch" | git apply
    elif ! sed 's/\r$//' "$patch" | git apply --reverse --check; then
        echo "JOTOFix Director patch does not match pinned source: $patch" >&2
        exit 1
    fi
    echo "JOTOFix Director patch active: $(basename "$patch")"
done
# Remove generic ScummVM menu and GUI dumping, but retain Director's
# MacGUI, error dialogs and the native Message XObject for now.
gui_patch="$root/engine/patches/0006-jotofix-remove-generic-menu-and-gui-dumper.patch"
if sed 's/\r$//' "$gui_patch" | git apply --check; then
    sed 's/\r$//' "$gui_patch" | git apply
elif ! sed 's/\r$//' "$gui_patch" | git apply --reverse --check; then
    echo "JOTOFix dedicated GUI patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix dedicated GUI patch active: generic main menu and GUI dumper removed"
# Start directly in the game, with no generic ScummVM splash.
splash_patch="$root/engine/patches/0007-jotofix-remove-startup-splash.patch"
if sed 's/\r$//' "$splash_patch" | git apply --check; then
    sed 's/\r$//' "$splash_patch" | git apply
elif ! sed 's/\r$//' "$splash_patch" | git apply --reverse --check; then
    echo "JOTOFix splash removal patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix startup splash removed"
# Replace the generic browser with the controller-first JOTOFix overlay.
controller_patch="$root/engine/patches/0009-jotofix-controller-save-dialog.patch"
if sed 's/\r$//' "$controller_patch" | git apply --check; then
    sed 's/\r$//' "$controller_patch" | git apply
elif ! sed 's/\r$//' "$controller_patch" | git apply --reverse --check; then
    echo "JOTOFix controller interface patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix controller save overlay patch active"
# Use a translucent, monochrome panel above the current game frame.
overlay_patch="$root/engine/patches/0010-jotofix-translucent-save-panels.patch"
if sed 's/\r$//' "$overlay_patch" | git apply --check; then
    sed 's/\r$//' "$overlay_patch" | git apply
elif ! sed 's/\r$//' "$overlay_patch" | git apply --reverse --check; then
    echo "JOTOFix translucent save panel patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix translucent save panels active"
# Reuse the save panel renderer for in-game alerts and confirmations.
message_ui_patch="$root/engine/patches/0011-jotofix-translucent-message-panels.patch"
if sed 's/\r$//' "$message_ui_patch" | git apply --check; then
    sed 's/\r$//' "$message_ui_patch" | git apply
elif ! sed 's/\r$//' "$message_ui_patch" | git apply --reverse --check; then
    echo "JOTOFix message panel patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix shared translucent save and message interface active"
# Keep only the compiled diagnostic theme; omit external launcher themes and icons.
theme_trim_patch="$root/engine/patches/0012-jotofix-remove-external-gui-themes.patch"
if sed 's/\r$//' "$theme_trim_patch" | git apply --check; then
    sed 's/\r$//' "$theme_trim_patch" | git apply
elif ! sed 's/\r$//' "$theme_trim_patch" | git apply --reverse --check; then
    echo "JOTOFix GUI resource trim patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix external ScummVM GUI themes and launcher icons removed"
ui_font_patch="$root/engine/patches/0013-jotofix-game-language-system-font.patch"
if sed 's/\r$//' "$ui_font_patch" | git apply --check; then
    sed 's/\r$//' "$ui_font_patch" | git apply
elif ! sed 's/\r$//' "$ui_font_patch" | git apply --reverse --check; then
    echo "JOTOFix edition language and system font patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix native UI language and font support active"
# Fixed right-stick arrows, controller/mouse cursor in modals, and native About.
controller_about_patch="$root/engine/patches/0014-jotofix-controller-cursor-about.patch"
if sed 's/\r$//' "$controller_about_patch" | git apply --check; then
    sed 's/\r$//' "$controller_about_patch" | git apply
elif ! sed 's/\r$//' "$controller_about_patch" | git apply --reverse --check; then
    echo "JOTOFix controller and About patch does not match pinned source" >&2
    exit 1
fi
# Use the launcher project's revision, not the pinned Director source revision.
export JOTOFIX_BUILD_REVISION="${JOTOFIX_BUILD_REVISION:-$(git -C "$root" rev-parse HEAD 2>/dev/null || echo local)}"
python3 - "$root/Cargo.toml" <<'PYABOUT'
from pathlib import Path
import os
import re
import sys
version = re.search(r'^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"', Path(sys.argv[1]).read_text(), re.M).group(1)
revision = os.environ["JOTOFIX_BUILD_REVISION"]
if revision != "local" and not re.fullmatch(r"[a-fA-F0-9]{7,40}", revision):
    raise SystemExit("Invalid JOTOFix build revision")
run = os.environ.get("GITHUB_RUN_NUMBER", "")
if run and not re.fullmatch(r"[0-9]{1,10}", run):
    raise SystemExit("Invalid JOTOFix build number")
build = f"Build {run} · {revision[:7]}" if run else revision[:7]
text = f"JOTOFix {version}-{revision[:7]} by Legluondunet"
Path("graphics/joto-build-info.h").write_text(
    f'#define JOTOFIX_ABOUT_TEXT "{text}"\n'
    f'#define JOTOFIX_VERSION_TEXT "{version}-{revision[:7]}"\n'
    f'#define JOTOFIX_RELEASE_TEXT "{version}"\n'
    f'#define JOTOFIX_BUILD_TEXT "{build}"\n', encoding="utf-8"
)
print(f"About: {text}")
PYABOUT
echo "JOTOFix right-stick arrows, modal cursor and About menu active"
game_cursor_patch="$root/engine/patches/0015-jotofix-game-cursor-and-cast-diagnostics.patch"
if sed 's/\r$//' "$game_cursor_patch" | git apply --check; then
    sed 's/\r$//' "$game_cursor_patch" | git apply
elif ! sed 's/\r$//' "$game_cursor_patch" | git apply --reverse --check; then
    echo "JOTOFix game cursor and cast diagnostics patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix game cursor reuse and cast diagnostics active"
stick_repeat_patch="$root/engine/patches/0016-jotofix-right-stick-key-repeat.patch"
if sed 's/\r$//' "$stick_repeat_patch" | git apply --check; then
    sed 's/\r$//' "$stick_repeat_patch" | git apply
elif ! sed 's/\r$//' "$stick_repeat_patch" | git apply --reverse --check; then
    echo "JOTOFix stick repeat patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix right-stick keyboard repeat active"
controller_menu_patch="$root/engine/patches/0017-jotofix-controller-menu-and-single-click.patch"
if sed 's/\r$//' "$controller_menu_patch" | git apply --check; then
    sed 's/\r$//' "$controller_menu_patch" | git apply
elif ! sed 's/\r$//' "$controller_menu_patch" | git apply --reverse --check; then
    echo "JOTOFix controller menu and one-click patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix unified directional controller controls and hold-to-show menu active"
step_mode_patch="$root/engine/patches/0018-jotofix-uniform-step-by-step.patch"
if sed 's/\r$//' "$step_mode_patch" | git apply --check; then
    sed 's/\r$//' "$step_mode_patch" | git apply
elif ! sed 's/\r$//' "$step_mode_patch" | git apply --reverse --check; then
    echo "JOTOFix uniform step-by-step patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix puzzle-specific repeat exception removed"
remove_step_mode_patch="$root/engine/patches/0019-jotofix-remove-step-mode.patch"
if sed 's/\r$//' "$remove_step_mode_patch" | git apply --check; then
    sed 's/\r$//' "$remove_step_mode_patch" | git apply
elif ! sed 's/\r$//' "$remove_step_mode_patch" | git apply --reverse --check; then
    echo "JOTOFix obsolete step mode removal patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix continuous controller arrows active in all puzzles"
wine_font_patch="$root/engine/patches/0020-jotofix-wine-system-font.patch"
if sed 's/\r$//' "$wine_font_patch" | git apply --check; then
    sed 's/\r$//' "$wine_font_patch" | git apply
elif ! sed 's/\r$//' "$wine_font_patch" | git apply --reverse --check; then
    echo "JOTOFix Wine system font patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix Windows GDI system font fallback active"
menu_stick_patch="$root/engine/patches/0021-jotofix-menu-stick-release-selection.patch"
if sed 's/\r$//' "$menu_stick_patch" | git apply --check; then
    sed 's/\r$//' "$menu_stick_patch" | git apply
elif ! sed 's/\r$//' "$menu_stick_patch" | git apply --reverse --check; then
    echo "JOTOFix menu stick release patch does not match pinned source" >&2
    exit 1
fi
echo "Replay historical controller menu selection patch"
menu_dispatch_patch="$root/engine/patches/0022-jotofix-menu-selection-dispatch-fix.patch"
if sed 's/\r$//' "$menu_dispatch_patch" | git apply --check; then
    sed 's/\r$//' "$menu_dispatch_patch" | git apply
elif ! sed 's/\r$//' "$menu_dispatch_patch" | git apply --reverse --check; then
    echo "JOTOFix menu selection dispatch fix does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix menu selection queued after event dispatch"
menu_reliability_patch="$root/engine/patches/0023-jotofix-menu-modal-quit-and-trigger-reliability.patch"
if sed 's/\r$//' "$menu_reliability_patch" | git apply --check; then
    sed 's/\r$//' "$menu_reliability_patch" | git apply
elif ! sed 's/\r$//' "$menu_reliability_patch" | git apply --reverse --check; then
    echo "JOTOFix modal quit and trigger reliability patch does not match pinned source" >&2
    exit 1
fi
echo "Replay historical modal quit and controller menu patch"
menu_request_patch="$root/engine/patches/0024-jotofix-r2-held-menu-request.patch"
if sed 's/\r$//' "$menu_request_patch" | git apply --check; then
    sed 's/\r$//' "$menu_request_patch" | git apply
elif ! sed 's/\r$//' "$menu_request_patch" | git apply --reverse --check; then
    echo "JOTOFix held R2 menu request patch does not match pinned source" >&2
    exit 1
fi
echo "Replay historical controller menu request patch"

hidden_menu_patch="$root/engine/patches/0025-jotofix-retain-hidden-game-menubar.patch"
if sed 's/\r$//' "$hidden_menu_patch" | git apply --check; then
    sed 's/\r$//' "$hidden_menu_patch" | git apply
elif ! sed 's/\r$//' "$hidden_menu_patch" | git apply --reverse --check; then
    echo "JOTOFix hidden game menu retention patch does not match pinned source" >&2
    exit 1
fi
echo "Replay historical retained menu patch (removed by 0087)"

save_manager_patch="$root/engine/patches/0026-jotofix-explicit-menu-click-and-automatic-saves.patch"
if sed 's/\r$//' "$save_manager_patch" | git apply --check; then
    sed 's/\r$//' "$save_manager_patch" | git apply
elif ! sed 's/\r$//' "$save_manager_patch" | git apply --reverse --check; then
    echo "JOTOFix explicit menu click and automatic saves patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix explicit menu clicks, automatic save names and confirmed deletion active"

location_cursor_patch="$root/engine/patches/0027-jotofix-cursor-coordinate-sync-and-location-names.patch"
if sed 's/\r$//' "$location_cursor_patch" | git apply --check; then
    sed 's/\r$//' "$location_cursor_patch" | git apply
elif ! sed 's/\r$//' "$location_cursor_patch" | git apply --reverse --check; then
    echo "JOTOFix cursor coordinate and save location patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix cursor coordinate continuity and map-based save labels active"

verified_map_patch="$root/engine/patches/0028-jotofix-verified-map-save-labels.patch"
if sed 's/\r$//' "$verified_map_patch" | git apply --check; then
    sed 's/\r$//' "$verified_map_patch" | git apply
elif ! sed 's/\r$//' "$verified_map_patch" | git apply --reverse --check; then
    echo "JOTOFix verified map save labels patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix verified map labels for all 169 navigation nodes active"
# Explicit file selection in Open, and interrupt Lingo execution on native quit.
open_selection_patch="$root/engine/patches/0029-jotofix-explicit-open-selection-and-quit-unwind.patch"
if sed 's/\r$//' "$open_selection_patch" | git apply --check; then
    sed 's/\r$//' "$open_selection_patch" | git apply
elif ! sed 's/\r$//' "$open_selection_patch" | git apply --reverse --check; then
    echo "JOTOFix explicit open selection and quit unwind patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix explicit Open selection and Lingo quit unwind active"
# Validate the original Jewels save envelope before restoring Lingo commands.
restore_validation_patch="$root/engine/patches/0030-jotofix-validate-save-streams-and-trace-restore.patch"
if sed 's/\r$//' "$restore_validation_patch" | git apply --check; then
    sed 's/\r$//' "$restore_validation_patch" | git apply
elif ! sed 's/\r$//' "$restore_validation_patch" | git apply --reverse --check; then
    echo "JOTOFix save validation patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix save stream validation and restore diagnostics active"

atomic_save_patch="$root/engine/patches/0031-jotofix-atomic-save-transactions.patch"
if sed 's/\r$//' "$atomic_save_patch" | git apply --check; then
    sed 's/\r$//' "$atomic_save_patch" | git apply
elif ! sed 's/\r$//' "$atomic_save_patch" | git apply --reverse --check; then
    echo "JOTOFix atomic save patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix validated atomic save transactions active"
about_credits_patch="$root/engine/patches/0032-jotofix-about-project-credits.patch"
if sed 's/\r$//' "$about_credits_patch" | git apply --check; then
    sed 's/\r$//' "$about_credits_patch" | git apply
elif ! sed 's/\r$//' "$about_credits_patch" | git apply --reverse --check; then
    echo "JOTOFix About credits patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix project credits, GPL license and cursor-only GitHub link active"
menu_style_patch="$root/engine/patches/0033-jotofix-menu-appearance-options.patch"
if sed 's/\r$//' "$menu_style_patch" | git apply --check; then
    sed 's/\r$//' "$menu_style_patch" | git apply
elif ! sed 's/\r$//' "$menu_style_patch" | git apply --reverse --check; then
    echo "JOTOFix menu appearance patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix three persistent menu appearances active"
navigation_save_patch="$root/engine/patches/0034-jotofix-restore-navigation-visibility-during-puzzle-saves.patch"
if sed 's/\r$//' "$navigation_save_patch" | git apply --check; then
    sed 's/\r$//' "$navigation_save_patch" | git apply
elif ! sed 's/\r$//' "$navigation_save_patch" | git apply --reverse --check; then
    echo "JOTOFix navigation save visibility patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix live MapNav visibility fallback during puzzle saves active"
puzzle_save_policy_patch="$root/engine/patches/0035-jotofix-respect-original-puzzle-save-availability.patch"
if sed 's/\r$//' "$puzzle_save_policy_patch" | git apply --check; then
    sed 's/\r$//' "$puzzle_save_policy_patch" | git apply
elif ! sed 's/\r$//' "$puzzle_save_policy_patch" | git apply --reverse --check; then
    echo "JOTOFix original puzzle save policy patch does not match pinned source" >&2
    exit 1
fi
echo "JOTOFix original puzzle save availability enforced"
bitmap_palette_patch="$root/engine/patches/0036-director-use-score-palette-for-missing-bitmap-palettes.patch"
if sed 's/\r$//' "$bitmap_palette_patch" | git apply --check; then
    sed 's/\r$//' "$bitmap_palette_patch" | git apply
elif ! sed 's/\r$//' "$bitmap_palette_patch" | git apply --reverse --check; then
    echo "Director bitmap palette fallback patch does not match pinned source" >&2
    exit 1
fi
echo "Director missing indexed bitmap palette fallback active"
for patch_name in \
    0037-director-resolve-initial-score-palette.patch \
    0038-director-d4-hidden-drag-source-mouseup.patch \
    0039-jotofix-refine-flat-retro-menu-appearance.patch \
    0040-jotofix-restore-retro-checkmarks-and-mouse-menu.patch \
    0041-director-d4-real-named-mouse-events.patch \
    0042-jotofix-sync-retained-menu-checkmarks.patch \
    0043-director-capture-correspondences-tile-release.patch \
    0044-director-normalize-right-click-and-guard-unpaired-tile-release.patch \
    0046-director-matte-palette-and-serialize-tile-gestures.patch \
    0048-director-serialize-mouse-actions.patch \
    0053-jotofix-integrated-menu-and-retro-pointer.patch \
    0054-director-safe-lingo-rectangles-and-diagnostics.patch \
    0055-director-correct-rectangle-offset.patch \
    0056-director-enclose-two-point-lingo-rectangles.patch \
    0057-jotofix-retro-cursor-for-all-ui-panels.patch \
    0058-jotofix-sdl3-controller-hotplug.patch \
    0059-jotofix-isolate-legacy-compatibility-trials.patch \
    0060-director-discard-busy-directional-keydowns.patch \
    0061-director-unify-input-action-admission.patch \
    0062-director-honor-indexed-palette-remap-policy.patch \
    0063-director-anticipate-one-held-input-action.patch \
    0064-director-detect-transferred-drag-source.patch \
    0065-director-clear-failed-video-playback-rate.patch \
    0066-director-index-resolved-resource-directories.patch \
    0067-jotofix-protect-menu-cursor-ownership.patch \
    0068-director-correct-video-playback-time-and-stop-state.patch \
    0069-director-preserve-recursive-frame-self-jumps.patch \
    0070-jotofix-lock-game-layer-windows.patch \
    0071-director-trace-short-score-pointer-dispatch.patch \
    0072-director-discard-expired-queued-key-repeats.patch \
    0073-director-restore-native-input-admission.patch \
    0074-jotofix-resync-retained-save-commands.patch \
    0075-jotofix-trace-native-menu-requests.patch \
    0076-director-render-installed-menubar-in-fullscreen.patch \
    0080-director-release-constraint-on-cast-type-change.patch \
    0081-jotofix-route-hidden-menu-shortcuts-to-lingo.patch \
    0082-director-initialize-new-cast-reload-state.patch \
    0083-director-preserve-bitmap-copy-flags.patch \
    0085-director-trial-remove-puzzle-specific-drag.patch \
    0086-director-pair-script-pointer-releases.patch \
    0087-jotofix-remove-r2-menu-fallback.patch \
    0088-director-trace-pointer-edge-routing.patch \
    0089-backends-preserve-input-during-virtual-mouse-warp.patch \
    0090-jotofix-trace-native-menu-script-decisions.patch \
    0091-director-guard-background-to-paired-sprite-release.patch \
    0092-director-respect-d4-window-title-drag-policy.patch \
    0093-director-generic-menu-cursor-ownership.patch \
    0095-jotofix-defer-save-availability-to-lingo.patch \
    0097-director-isolate-installed-menu-command-ids.patch \
    0098-director-restore-native-missing-handler-dispatch.patch \
    0100-director-create-missing-script-metadata.patch \
    0101-director-respect-failed-state-thaw.patch \
    0102-director-invalidate-cast-name-cache.patch \
    0103-director-route-key-events-to-focus.patch \
    0106-backends-select-last-used-sdl3-controller.patch \
    0108-jotofix-rasterize-overlay-text-at-output-resolution.patch \
    0115-director-backport-narrow-matte-scan.patch \
    0116-director-backport-builtin-script-errors.patch \
    0117-director-backport-preloadcast.patch \
    0118-jotofix-support-english-v201.patch \
    0119-director-parse-movieidx-ne-relocations.patch \
    0120-director-implement-windows-cursor-xobject.patch \
    0124-director-skip-empty-video-window-redraw.patch \
    0125-jotofix-support-english-v200-quicktime-cd.patch \
    0126-director-preserve-foreign-score-loops.patch \
    0127-director-coalesce-video-end-presentation.patch \
    0128-director-bound-video-handoff-to-scene.patch \
    0129-director-preserve-video-handoff-across-window-updates.patch \
    0130-director-trace-video-presentation-and-text-updates.patch \
    0131-jotofix-lingo-map-save-location.patch \
    0132-director-guard-video-handoff-across-frames.patch \
    0133-jotofix-support-german-windows.patch \
    0134-jotofix-german-ui.patch \
    0135-jotofix-german-save-labels.patch \
    0136-jotofix-about-game-edition.patch \
    0137-jotofix-about-two-sections.patch \
    0138-jotofix-director7-english-v300.patch \
    0139-jotofix-director7-projector-quicktime.patch \
    0140-director7-quicktime-member-and-sprite-properties.patch \
    0141-director7-keep-score-behaviors-on-puppet-sprites.patch \
    0142-director7-refresh-video-sprite-after-loading.patch \
    0143-director7-route-immediate-presses-to-behaviors.patch \
    0144-director7-fileio-and-jmb-saves.patch \
    0145-director7-load-film-loop-scores.patch \
    0146-director7-retain-score-video-bounds.patch \
    0147-director7-name-beetle-moves-saves.patch \
    0148-director7-legacy-text-cast-type.patch \
    0149-director7-name-all-puzzle-saves.patch \
    0150-director7-resolve-extensionless-quicktime-links.patch \
    0151-director7-read-all-xmed-text-records.patch \
    0152-director7-mask-transparent-text-xtras.patch \
    0153-director7-decode-embedded-pfr1-and-xmed-styles.patch \
    0154-director7-correct-pfr1-tangent-control-coordinates.patch \
    0155-jewels-v300-correct-navigation-d6-destination.patch \
    0156-director-handle-unresolved-empty-linked-bitmaps.patch \
    0157-director-skip-expired-sprite-behavior-events.patch \
    0158-director7-retain-transferred-behavior-drag-source.patch \
    0159-director-share-visual-drag-release-ownership.patch \
    0160-director-poll-input-after-stage-updates.patch \
    0161-director4-pair-overlapping-pointer-buttons.patch; do
    patch_path="$root/engine/patches/$patch_name"
    if sed 's/\r$//' "$patch_path" | git apply --check; then
        sed 's/\r$//' "$patch_path" | git apply
    elif ! sed 's/\r$//' "$patch_path" | git apply --reverse --check; then
        echo "JOTOFix patch $patch_name does not match pinned source" >&2
        exit 1
    fi
    echo "Applied $patch_name"
done
python3 "$root/tools/test-cast-script-metadata.py" "$source_dir"
python3 "$root/tools/test-lingo-thaw.py" "$source_dir"
python3 "$root/tools/test-cast-name-cache.py" "$source_dir"
# Verify the score behavior handoff and dispatch of physical pointer events together.
python3 "$root/tools/test-director7-behaviors.py" "$source_dir"
python3 "$root/tools/test-director7-behavior-drag-release.py" "$source_dir"
python3 "$root/tools/test-director4-button-overlap.py" "$source_dir"
python3 "$root/tools/test-director-stage-input-cadence.py" "$source_dir"
python3 "$root/tools/test-key-event-focus.py" "$source_dir"
python3 "$root/tools/test-sdl3-last-used-controller.py" "$source_dir"
python3 "$root/tools/test-overlay-text.py" "$source_dir"
python3 "$root/tools/test-narrow-matte-scan.py" "$source_dir"
python3 "$root/tools/test-builtin-script-errors.py" "$source_dir"
python3 "$root/tools/test-preloadcast.py" "$source_dir"
python3 "$root/tools/test-movieidx-ne.py" "$source_dir"
python3 "$root/tools/test-win-cursor-xobject.py" "$source_dir"
python3 "$root/tools/test-foreign-score-loop.py" "$source_dir"
python3 "$root/tools/test-video-handoff.py" "$source_dir"
python3 "$root/tools/test-director7-video-assignment.py" "$source_dir"
python3 "$root/tools/test-director7-film-loops.py" "$source_dir"
python3 "$root/tools/test-director7-jmb-saves.py" "$source_dir"
# This regression also covers the 24 room titles and legacy JMB filenames.
python3 "$root/tools/test-director7-beetle.py" "$source_dir"
python3 "$root/tools/test-director7-mov-paths.py" "$source_dir"
python3 "$root/tools/test-director7-xmed.py" "$source_dir"
python3 "$root/tools/test-director7-text-ink.py" "$source_dir"
python3 "$root/tools/test-director7-xmed-style.py" "$source_dir"
python3 "$root/tools/test-director7-pfr1.py" "$source_dir"
python3 "$root/tools/test-director7-navigation.py" "$source_dir"
python3 "$root/tools/test-empty-linked-bitmaps.py" "$source_dir"
python3 "$root/tools/test-director6-expired-behavior-events.py" "$source_dir"
# Keep debug info in the executable itself (no unpackaged .dwo files).
# The configure probe will reject the deliberately disabled DWARF packer.
sdl_major="${JOTOFIX_SDL_MAJOR:-3}"
sdl_options=()
case "$sdl_major" in
    3)
        pkg-config --atleast-version=3.2.0 sdl3 || {
            echo "JOTOFix requires SDL 3.2.0 or newer" >&2; exit 1;
        }
        echo "Building with SDL3 $(pkg-config --modversion sdl3)"
        sdl_options+=(--prefer-sdl3)
        ;;
    *) echo "JOTOFix requires SDL3 (requested SDL$sdl_major)" >&2; exit 1 ;;
esac
# Opt-in Windows experiment: select static archives during configure probes
# as well as final linking. pkgconf's private dependency flags are needed by
# libraries such as FreeType. Do not change the validated Linux build.
if [[ "${JOTOFIX_WINDOWS_STATIC:-0}" == 1 ]]; then
    case "$(uname -s)" in MINGW*|MSYS*|UCRT*) ;; *) exit 1 ;; esac
    export LDFLAGS="${LDFLAGS:-} -static"
    pkgconf_wrapper="$root/build/static-pkgconf"
    mkdir -p "$pkgconf_wrapper"
    cat > "$pkgconf_wrapper/pkg-config" <<'PKGCONF'
#!/usr/bin/env bash
exec "${MINGW_PREFIX:-/mingw64}/bin/pkgconf.exe" --static "$@"
PKGCONF
    chmod +x "$pkgconf_wrapper/pkg-config"
    export PATH="$pkgconf_wrapper:$PATH"
    echo "Static dependency flags:"
    pkg-config --libs freetype2 libpng sdl3
fi
# Optional player build: omit the Dear ImGui graphical debugger and its fonts.
# Retain the normal debug/logging configuration and all Director game resources.
imgui_options=()
case "${JOTOFIX_DISABLE_IMGUI:-0}" in
    0) ;;
    1) imgui_options+=(--disable-imgui) ;;
    *) echo "Invalid JOTOFIX_DISABLE_IMGUI value" >&2; exit 1 ;;
esac
DWP=false ./configure "${sdl_options[@]}" "${imgui_options[@]}" --disable-all-engines --enable-engine-static=director \
    --disable-detection-full --enable-gif --disable-mikmod \
    --disable-cloud --disable-libcurl --disable-eventrecorder --disable-tts \
    --disable-mt32emu --disable-lua --disable-nuked-opl --disable-discord \
    --disable-sdlnet --disable-translation --enable-debug --enable-optimizations
if grep -Eq '^#define[[:space:]]+USE_TRANSLATION([[:space:]]|$)' config.h; then
    echo "JOTOFix must not compile generic translation support" >&2; exit 1
fi
if ! grep -Eq '^#define[[:space:]]+USE_FREETYPE2([[:space:]]|$)' config.h; then
    echo "JOTOFix requires FreeType for system UI fonts" >&2; exit 1
fi
# Fontconfig is a normal shared OS library on Linux; never bundle its fonts.
if [[ "$(uname -s)" == Linux ]]; then
    pkg-config --exists fontconfig || { echo "Install the Fontconfig development package" >&2; exit 1; }
    printf '\nCXXFLAGS += -DJOTOFIX_USE_FONTCONFIG %s\nLIBS += %s\n' \
        "$(pkg-config --cflags fontconfig)" "$(pkg-config --libs fontconfig)" >> config.mk
fi
if grep -Eq '^#define[[:space:]]+DISABLE_GUI_BUILTIN_THEME([[:space:]]|$)' config.h; then
    echo "JOTOFix requires the compiled diagnostic theme after removing external themes" >&2; exit 1
fi
if [[ "${JOTOFIX_DISABLE_IMGUI:-0}" == 1 ]]; then
    if grep -Eq '^#define[[:space:]]+USE_IMGUI([[:space:]]|$)' config.h; then
        echo "ImGui unexpectedly enabled" >&2; exit 1
    fi
    echo "JOTOFix graphical ImGui debugger disabled; regular debug logging retained"
fi
# Opt-in dead-section elimination for ELF and MinGW PE builds. Append after configure
# so that its feature probes and normal optimization level are unchanged.
case "${JOTOFIX_GC_SECTIONS:-0}" in
    0) ;;
    1)
        if [[ "${JOTOFIX_INTEGRATED:-0}" != 1 ]]; then
            echo "GC sections requires an integrated build" >&2
            exit 1
        fi
        case "$(uname -s)" in
            Linux) ;;
            MINGW*|MSYS*|UCRT*)
                if [[ "${JOTOFIX_WINDOWS_STATIC:-0}" != 1 ]]; then
                    echo "GC sections on Windows requires the static build" >&2
                    exit 1
                fi
                ;;
            *) echo "GC sections: unsupported platform" >&2; exit 1 ;;
        esac
        cat >> config.mk <<'JOTO_GC_FLAGS'

# JOTOFix section-level size optimization
CXXFLAGS += -ffunction-sections -fdata-sections
LDFLAGS += -Wl,--gc-sections
JOTO_GC_FLAGS
        echo "JOTOFix GC sections enabled: -ffunction-sections -fdata-sections -Wl,--gc-sections"
        ;;
    *) echo "Invalid JOTOFIX_GC_SECTIONS value" >&2; exit 1 ;;
esac
# Opt-in size optimization: append after configure so -Os supersedes its
# default -O level without changing feature detection or other flags.
case "${JOTOFIX_OPTIMIZE_SIZE:-0}" in
    0) ;;
    1)
        if [[ "${JOTOFIX_INTEGRATED:-0}" != 1 ]]; then
            echo "Size optimization requires an integrated build" >&2
            exit 1
        fi
        case "$(uname -s)" in
            Linux) ;;
            MINGW*|MSYS*|UCRT*)
                if [[ "${JOTOFIX_WINDOWS_STATIC:-0}" != 1 ]]; then
                    echo "Size optimization on Windows requires the static build" >&2
                    exit 1
                fi
                ;;
            *) echo "Size optimization: unsupported platform" >&2; exit 1 ;;
        esac
        cat >> config.mk <<'JOTO_SIZE_FLAGS'

# JOTOFix experimental C++ optimization level
CXXFLAGS += -Os
JOTO_SIZE_FLAGS
        echo "JOTOFix C++ size optimization enabled: -Os"
        ;;
    *) echo "Invalid JOTOFIX_OPTIMIZE_SIZE value" >&2; exit 1 ;;
esac
# Opt-in C++ link-time optimization. Keep Rust and SDL build settings
# unchanged; use the compiler driver for the final native link.
case "${JOTOFIX_CPP_LTO:-0}" in
    0) ;;
    1)
        if [[ "${JOTOFIX_INTEGRATED:-0}" != 1 || "${JOTOFIX_OPTIMIZE_SIZE:-0}" != 1 ]]; then
            echo "C++ LTO experiment requires integrated runtime and -Os" >&2
            exit 1
        fi
        case "$(uname -s)" in
            Linux) ;;
            MINGW*|MSYS*|UCRT*)
                if [[ "${JOTOFIX_WINDOWS_STATIC:-0}" != 1 ]]; then
                    echo "C++ LTO experiment requires static Windows dependencies" >&2
                    exit 1
                fi
                ;;
            *) echo "C++ LTO experiment: unsupported platform" >&2; exit 1 ;;
        esac
        cat >> config.mk <<'JOTO_LTO_FLAGS'

# JOTOFix experimental C++ LTO, with bounded parallelism
CXXFLAGS += -flto=2
LDFLAGS += -Os -flto=2
JOTO_LTO_FLAGS
        echo "JOTOFix C++ LTO enabled: -flto=2 (link -Os)"
        ;;
    *) echo "Invalid JOTOFIX_CPP_LTO value" >&2; exit 1 ;;
esac
# Opt-in removal of duplicate Win32 resources. Keep the three Rust assets
# and their cache restoration unchanged, along with PE metadata and icons.
case "${JOTOFIX_TRIM_WIN_RESOURCES:-0}" in
    0) ;;
    1)
        case "$(uname -s)" in
            MINGW*|MSYS*|UCRT*) ;;
            *) echo "Resource trim requires Windows" >&2; exit 1 ;;
        esac
        if [[ "${JOTOFIX_INTEGRATED:-0}" != 1 || "${JOTOFIX_WINDOWS_STATIC:-0}" != 1 ]]; then
            echo "Resource trim requires integrated static Windows build" >&2
            exit 1
        fi
        python3 - <<'PYRESOURCES'
from pathlib import Path
import re

# Three assets are restored by the launcher; CJK fonts are omitted as on Linux.
data = Path("dists/engine-data")
for file, names in [
    (data / "engine_data_core.mk", ["classicmacfonts.dat", "macgui.dat"]),
    (data / "engine_data.mk", ["fonts.dat"]),
    (data / "engine_data_big.mk", ["fonts-cjk.dat"]),
]:
    source = file.read_text()
    for name in names:
        pattern = r"(?m)^DIST_FILES_LIST[ \t]*\+=[ \t]*(dists/engine-data/" + re.escape(name) + r")[ \t]*$"
        matches = list(re.finditer(pattern, source))
        if len(matches) != 1:
            raise SystemExit(f"Unexpected resource declaration: {file}: {name}")
        asset = Path(matches[0].group(1))
        print(f"JOTOFix omitted PE resource {name}: {asset.stat().st_size} bytes")
        source = re.sub(pattern, "", source)
    file.write_text(source)
PYRESOURCES
        ;;
    *) echo "Invalid JOTOFIX_TRIM_WIN_RESOURCES value" >&2; exit 1 ;;
esac
# Do not silently fall back to another SDL version.
grep -Eq "^USE_SDL${sdl_major}[[:space:]]*=[[:space:]]*1[[:space:]]*$" config.mk
if [[ "${JOTOFIX_WINDOWS_STATIC:-0}" == 1 ]]; then
    # Keep every codec/font feature present in the validated Windows build.
    # A probe failure must not silently downgrade the runtime.
    for feature in USE_FREETYPE2 USE_JPEG USE_PNG USE_ZLIB; do
        if ! grep -Eq "^#define[[:space:]]+$feature([[:space:]]|$)" config.h; then
            echo "Required feature missing from static configuration: $feature" >&2
            exit 1
        fi
    done
    grep '^LIBS[[:space:]]*[:+?]*=' config.mk || true
fi
case "$(uname -s)" in
    MINGW*|MSYS*|UCRT*) exe=JOTOFixEngine.exe ;;
    *) exe=JOTOFixEngine ;;
esac
integrated="${JOTOFIX_INTEGRATED:-0}"
if [[ "$integrated" == 1 ]]; then
    rust_target=()
    cargo_cmd=(cargo +stable)
    rust_target_dir="$root/build/rust-integrated"
    case "$(uname -s)" in
        Linux)
            entry=backends/platform/sdl/posix/posix-main.cpp
            platform=linux
            exe=JOTOFix
            ;;
        MINGW*|MSYS*|UCRT*)
            entry=backends/platform/sdl/win32/win32-main.cpp
            platform=windows
            exe=JOTOFix.exe
            rust_target=(--target x86_64-pc-windows-gnu)
            mingw_prefix="${MINGW_PREFIX:-/mingw64}"
            export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER="$(cygpath -m "$mingw_prefix/bin/gcc.exe")"
            if [[ "${MSYSTEM:-}" == UCRT64 ]]; then
                # Use MSYS2's UCRT-native Rust toolchain, not rustup's
                # MSVCRT GNU distribution, to match the C++ runtime.
                cargo_cmd=("$mingw_prefix/bin/cargo.exe")
                export RUSTC="$(cygpath -m "$mingw_prefix/bin/rustc.exe")"
                export RUSTDOC="$(cygpath -m "$mingw_prefix/bin/rustdoc.exe")"
            fi
            ;;
        *) echo "Unsupported integrated platform" >&2; exit 1 ;;
    esac
    # Compile the original entry point with a small Rust/Director dispatcher.
    # Preserve the upstream build's own library order and append Rust's native dependencies.
    python3 - "$entry" "$platform" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
needle = "int main(int argc, char *argv[]) {"
replacement = """extern "C" int jotofix_rust_main(int argc, const char *const *argv);

int main(int argc, char *argv[]) {
    if (argc < 2 || strcmp(argv[1], "--internal-engine") != 0)
        return jotofix_rust_main(argc, argv);
    for (int i = 1; i < argc - 1; ++i)
        argv[i] = argv[i + 1];
    argv[--argc] = nullptr;
"""
if sys.argv[2] == "windows":
    declaration = 'extern "C" int jotofix_rust_main(int argc, const char *const *argv);\n\n'
    if declaration not in s:
        assert s.count(needle) == 1
        s = s.replace(needle, declaration + needle)
        # Win32 already converts the native command line to UTF-8. Keep its
        # original argument allocation intact for freeArgvUtf8 at shutdown.
        marker = "\t// Create our OSystem instance"
        dispatch = """    if (argc < 2 || strcmp(argv[1], "--internal-engine") != 0) {
        int result = jotofix_rust_main(argc, argv);
#ifdef UNICODE
        Win32::freeArgvUtf8(argc, argv);
#endif
        return result;
    }
    char *internalArg = argv[1];
    argv[1] = argv[0];

"""
        assert s.count(marker) == 1
        s = s.replace(marker, dispatch + marker)
        old = "int res = scummvm_main(argc, argv);"
        assert s.count(old) == 1
        s = s.replace(old, "int res = scummvm_main(argc - 1, argv + 1);\n\targv[1] = internalArg;")
        # SDL3 no longer includes SDL_main.h implicitly.
        winmain = "int __stdcall WinMain("
        assert s.count(winmain) == 1
        s = s.replace(winmain, "int main(int argc, char *argv[]);\n\n" + winmain)
        p.write_text(s)
    # SDL3 no longer includes SDL_syswm.h or windows.h. Use the supported
    # native-window property API and explicitly declare the Win32 types.
    window_header = p.with_name("win32-window.h")
    header = window_header.read_text()
    include = '#include "backends/platform/sdl/sdl-window.h"'
    if "#include <windows.h>" not in header:
        assert header.count(include) == 1
        header = header.replace(include, include + """
#if SDL_VERSION_ATLEAST(3, 0, 0)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif""")
        window_header.write_text(header)
    window_source = p.with_name("win32-window.cpp")
    source = window_source.read_text()
    marker = "HWND SdlWindow_Win32::getHwnd() {"
    if "SDL_PROP_WINDOW_WIN32_HWND_POINTER" not in source:
        assert source.count(marker) == 1
        source = source.replace(marker, marker + """
#if SDL_VERSION_ATLEAST(3, 0, 0)
    SDL_Window *window = getSDLWindow();
    return window ? static_cast<HWND>(SDL_GetPointerProperty(
        SDL_GetWindowProperties(window), SDL_PROP_WINDOW_WIN32_HWND_POINTER, nullptr)) : nullptr;
#else""")
        end = "\treturn nullptr;\n}"
        assert source.count(end) == 1
        source = source.replace(end, "\treturn nullptr;\n#endif\n}")
        window_source.write_text(source)
elif replacement not in s:
    assert s.count(needle) == 1
    p.write_text(s.replace(needle, replacement))
PY
    # Use the user's original icon locally. Never fall back to ScummVM branding.
    cp "$root/engine/jotofix-icon.inc" backends/platform/sdl/jotofix-icon.inc
    python3 - "$platform" "$root/Cargo.toml" <<'PYICON'
from pathlib import Path
import re
import sys
p = Path("backends/platform/sdl/sdl-window.cpp")
s = p.read_text()
old_include = '#include "icons/scummvm.xpm"'
new_include = '#include "backends/platform/sdl/jotofix-icon.inc"'
marker = "// No generic ScummVM fallback icon in the dedicated player."
if marker not in s:
    assert s.count(old_include) == 1
    s = s.replace(old_include, "" if new_include in s else new_include)
    s = s.replace('_windowCaption("ScummVM")', '_windowCaption("JOTOFix")')
    entry = "void SdlWindow::setupIcon() {"
    assert s.count(entry) == 1
    start = s.index(entry)
    end = s.index("\n}\n", start) + 2
    assert "scummvm_icon" in s[start:end]
    s = s[:start] + """void SdlWindow::setupIcon() {
    // No generic ScummVM fallback icon in the dedicated player.
#if SDL_VERSION_ATLEAST(3, 0, 0)
    setupJotoOriginalIcon(_window);
#endif
}""" + s[end:]
    p.write_text(s)
if sys.argv[1] == "windows":
    p = Path("backends/platform/sdl/win32/win32-window.cpp")
    s = p.read_text()
    entry = "void SdlWindow_Win32::setupIcon() {"
    dispatch = """
#if SDL_VERSION_ATLEAST(3, 0, 0)
    // Let SDL3 apply the original icon to the native Windows window.
    SdlWindow::setupIcon();
    return;
#endif"""
    if dispatch not in s:
        assert s.count(entry) == 1
        p.write_text(s.replace(entry, entry + dispatch))
    # No copyrighted game art is included in CI. The user can personalize
    # a local copy with the exact icon read from their own installed game.
    p = Path("dists/scummvm.rc")
    s = p.read_text()
    for line in ('IDI_ICON               ICON    "icons/scummvm.ico"\n',
                 'IDI_COUNT              ICON    "icons/count.ico"\n',
                 'ID_GDF_XML             DATA    "dists/win32/scummvm.gdf.xml"\n'):
        s = s.replace(line, "")
    version = re.search(r'^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"',
                        Path(sys.argv[2]).read_text(), re.M).group(1)
    numeric = version.replace(".", ",") + ",0"
    s = s.replace("SCUMMVM_VER_MAJOR,SCUMMVM_VER_MINOR,SCUMMVM_VER_PATCH,0", numeric)
    s = s.replace('SCUMMVM_VERSION "\\0"', f'"{version}\\0"')
    for key, value in {
        "Comments": "JOTOFix; derived from the ScummVM Director engine",
        "CompanyName": "JOTOFix project",
        "FileDescription": "JOTOFix - Jewels of the Oracle runtime",
        "InternalName": "JOTOFix",
        "OriginalFilename": "JOTOFix.exe",
        "ProductName": "JOTOFix",
    }.items():
        pattern = rf'(^\s*VALUE "{key}", )"[^"]*"'
        s, count = re.subn(pattern, lambda m: m.group(1) + f'"{value}\\0"', s, flags=re.M)
        assert count == 1, key
    p.write_text(s)
PYICON
    # Cargo reports the platform-specific native dependencies of the staticlib.
    # Use a distinct target directory to avoid mixing standalone and integrated builds.
    # Reuse the engine's existing zlib dependency; do not silently disable it.
    grep -Eq '^#define[[:space:]]+USE_ZLIB([[:space:]]|$)' config.h
    export JOTOFIX_ENGINE_SOURCE="$source_dir"
    export CARGO_TARGET_DIR="$rust_target_dir"
    if [[ "$platform" == windows ]]; then
        export JOTOFIX_ENGINE_SOURCE="$(cygpath -m "$source_dir")"
        export CARGO_TARGET_DIR="$(cygpath -m "$rust_target_dir")"
    fi
    (cd "$root" && "${cargo_cmd[@]}" test "${rust_target[@]}" --locked --offline --release --lib --features integrated)
    rust_output="$(cd "$root" && "${cargo_cmd[@]}" rustc "${rust_target[@]}" --locked --offline --release --lib --features integrated -- --print native-static-libs 2>&1)" || { echo "$rust_output" >&2; exit 1; }
    echo "$rust_output"
    rust_lib="$rust_target_dir/release/libjotofix.a"
    if [[ "$platform" == windows ]]; then
        rust_lib="$rust_target_dir/x86_64-pc-windows-gnu/release/libjotofix.a"
    fi
    rust_native_libs="$(printf '%s\n' "$rust_output" | sed -n 's/^.*native-static-libs: //p' | tail -n 1)"
    test -f "$rust_lib"
    test -n "$rust_native_libs"
    make -f Makefile -f "$root/tools/integrated.mk" -j"${JOBS:-$(getconf _NPROCESSORS_ONLN)}" \
        EXECUTABLE="$exe" JOTOFIX_RUST_LIB="$rust_lib" JOTOFIX_RUST_NATIVE_LIBS="$rust_native_libs"
else
    make -j"${JOBS:-$(getconf _NPROCESSORS_ONLN)}" EXECUTABLE="$exe"
fi
mkdir -p "$root/build/engine/docs"
cp "$exe" "$root/build/engine/"
cp COPYING COPYRIGHT "$root/build/engine/docs/"
# The integrated build embeds these exact assets in Rust. Only the fallback
# two-executable layout needs an external resource package.
if [[ "$integrated" != 1 ]]; then
    mkdir -p "$root/build/engine/runtime-data"
    cp dists/engine-data/classicmacfonts.dat dists/engine-data/macgui.dat \
       dists/engine-data/fonts.dat \
       "$root/build/engine/runtime-data/"
fi
# Verify that the development executable still starts after packaging.
if [[ "$integrated" == 1 ]]; then
    "$root/build/engine/$exe" --version
    "$root/build/engine/$exe" --help | grep -- --install-only
    "$root/build/engine/$exe" --internal-engine --version
    "$root/build/engine/$exe" --internal-engine --list-engines
else
    "$root/build/engine/$exe" --version
    "$root/build/engine/$exe" --list-engines
fi





