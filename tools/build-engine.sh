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
# Opt-in diagnostic only: trace stone_29 grid reads/writes and movement
# dispatch without changing Lingo semantics or original game data.
case "${JOTOFIX_STONE29_TRACE:-0}" in
    0) ;;
    4|5|6)
        python3 - <<'PYOWNER'
from pathlib import Path

# Restore normal event polling. Trace only context changes, not each
# bytecode or grid operation. Never dereference a former state pointer.
def edit(path, old, new):
    p = Path(path)
    s = p.read_text()
    assert s.count(old) == 1, (path, old)
    p.write_text(s.replace(old, new))

edit("engines/director/lingo/lingo.cpp",
    "\t\t\t_vm->processSysEvents();",
    """			Window *pollWindow = _vm->getCurrentWindow();
			LingoState *pollState = _state;
			const bool busy = !_state->callstack.empty();
			const uint pollPC = _state->pc;
			const uint pollDepth = _state->callstack.size();
			const bool matchedOwner = pollWindow && pollWindow->getLingoState() == pollState;
			if (busy && !matchedOwner)
				warning("JOTO owner mismatch before poll window=%p state=%p pc=%u depth=%u",
					(void *)pollWindow, (void *)pollState, pollPC, pollDepth);
			_vm->processSysEvents();
			if (busy && (_state != pollState || _vm->getCurrentWindow() != pollWindow || _state->pc != pollPC || _state->callstack.size() != pollDepth))
				warning("JOTO poll transition window=%p->%p state=%p->%p pc=%u->%u depth=%u->%u matchedBefore=%d matchedAfter=%d abort=%d freeze=%d playdone=%d",
					(void *)pollWindow, (void *)_vm->getCurrentWindow(), (void *)pollState, (void *)_state,
					pollPC, (unsigned)_state->pc, pollDepth, (unsigned)_state->callstack.size(), matchedOwner,
					_vm->getCurrentWindow()->getLingoState() == _state, _abort, _freezeState, _playDone);""")

edit("engines/director/lingo/lingo-code.cpp",
    "\t_state = window->getLingoState();",
    """	LingoState *next = window->getLingoState();
	if (_state && _state != next)
		warning("JOTO state switch window=%p old=%p new=%p newDepth=%u",
			(void *)window, (void *)_state, (void *)next, (unsigned)next->callstack.size());
	_state = next;""")

edit("engines/director/events.cpp",
    "\t\tprev->incRefCount();\n\t\tg_director->setCurrentWindow(this);",
    """		prev->incRefCount();
		LingoState *entryState = g_lingo->_state;
		const bool busy = entryState && !entryState->callstack.empty();
		const bool matched = entryState == prev->getLingoState();
		if (busy && (prev != this || !matched))
			warning("JOTO event route type=%d previous=%p target=%p state=%p previousOwner=%p matched=%d",
				(int)event.type, (void *)prev, (void *)this, (void *)entryState, (void *)prev->getLingoState(), matched);
		g_director->setCurrentWindow(this);""")
edit("engines/director/events.cpp",
    "\t\tg_director->setCurrentWindow(prev);\n\t\tprev->decRefCount();\n\t\tg_lingo->switchStateFromWindow();",
    """		g_director->setCurrentWindow(prev);
		g_lingo->switchStateFromWindow();
		if (busy && g_lingo->_state != entryState)
			warning("JOTO event restore type=%d previous=%p target=%p state=%p->%p matchedBefore=%d",
				(int)event.type, (void *)prev, (void *)this, (void *)entryState, (void *)g_lingo->_state, matched);
		prev->decRefCount();""")

edit("engines/director/window.cpp",
    "void Window::moveLingoState(Window *target) {\n\tif (target == this)\n\t\treturn;",
    """void Window::moveLingoState(Window *target) {
	if (target == this)
		return;
	warning("JOTO state move from=%p to=%p state=%p depth=%u targetState=%p targetDepth=%u",
		(void *)this, (void *)target, (void *)_lingoState, (unsigned)_lingoState->callstack.size(),
		(void *)target->_lingoState, (unsigned)target->_lingoState->callstack.size());""")
edit("engines/director/window.cpp",
    "void Window::freezeLingoState() {",
    """void Window::freezeLingoState() {
	warning("JOTO state freeze window=%p state=%p depth=%u",
		(void *)this, (void *)_lingoState, (unsigned)_lingoState->callstack.size());""")
edit("engines/director/window.cpp",
    'warning("Can\'t thaw a Lingo state in mid-execution, ignoring");',
    '''warning("Can't thaw a Lingo state in mid-execution, ignoring");
		warning("JOTO thaw refused window=%p state=%p depth=%u frozen=%u",
			(void *)this, (void *)_lingoState, (unsigned)_lingoState->callstack.size(), (unsigned)_frozenLingoStates.size());''')

# Trial 5: immediate input dispatch must not rely solely on the current
# window's stack, since system events temporarily select other windows.
# Use an interpreter-wide execution depth and existing input queues.
import os
if os.environ.get("JOTOFIX_STONE29_TRACE") in ("5", "6"):
    edit("engines/director/lingo/lingo.h",
         "\tLingoState *_state;",
         "\tLingoState *_state;\n\tuint _executionDepth = 0;")
    edit("engines/director/lingo/lingo.cpp",
         "bool Lingo::execute(int targetFrame) {",
         """bool Lingo::execute(int targetFrame) {
	struct ExecutionScope {
		uint &depth;
		explicit ExecutionScope(uint &d) : depth(d) { ++depth; }
		~ExecutionScope() { --depth; }
	} executionScope(_executionDepth);""")
    edit("engines/director/lingo/lingo-events.cpp",
         "\tif ((!_lingo->_state->callstack.empty()) || (_lingo->_currentInputEvent.type != VOIDSYM)) {",
         """	if (_lingo->_executionDepth != 0 && _lingo->_state->callstack.empty())
		warning("JOTO queued cross-context input event=%d executionDepth=%u", (int)event, _lingo->_executionDepth);
	if (_lingo->_executionDepth != 0 || !_lingo->_state->callstack.empty() || _lingo->_currentInputEvent.type != VOIDSYM) {""")
    edit("engines/director/lingo/lingo-events.cpp",
         "\tif (isInputEvent && _currentInputEvent.type != VOIDSYM) {",
         "\tif (isInputEvent && (_executionDepth != 0 || _currentInputEvent.type != VOIDSYM)) {")
    # Keep anomalies, silence the high-volume ordinary state operations.
    for file in ("engines/director/lingo/lingo-code.cpp", "engines/director/window.cpp", "engines/director/events.cpp"):
        p = Path(file)
        source = p.read_text()
        import re
        source = re.sub(r'\bwarning\("JOTO (state switch|state move|state freeze|event route)\b', r'debug(9, "JOTO \1', source)
        p.write_text(source)


# Trial 6: keep window selection and Lingo state selection paired for
# cross-window event dispatch when both ownership and target idleness
# can be established. Do not overwrite or migrate a busy target state.
if os.environ.get("JOTOFIX_STONE29_TRACE") == "6":
    p = Path("engines/director/lingo/lingo-events.cpp")
    source = p.read_text()
    old = """	_vm->setCurrentWindow(this->getWindow());
	_lingo->processEvents(queue, false);
	if (savedWindow) {
		_vm->setCurrentWindow(savedWindow);
		savedWindow->decRefCount();
	}"""
    new = """	Window *targetWindow = this->getWindow();
	const bool crossWindow = savedWindow && targetWindow != savedWindow;
	const bool syncState = crossWindow &&
		_lingo->_state == savedWindow->getLingoState() &&
		targetWindow->getLingoState()->callstack.empty();
	if (crossWindow && !syncState)
		warning("JOTO event context sync skipped event=%d previous=%p target=%p matched=%d targetDepth=%u",
			(int)event, (void *)savedWindow, (void *)targetWindow,
			_lingo->_state == savedWindow->getLingoState(),
			(unsigned)targetWindow->getLingoState()->callstack.size());
	_vm->setCurrentWindow(targetWindow);
	if (syncState) {
		_lingo->switchStateFromWindow();
		warning("JOTO event context synchronized event=%d", (int)event);
	}
	_lingo->processEvents(queue, false);
	if (savedWindow) {
		_vm->setCurrentWindow(savedWindow);
		if (syncState)
			_lingo->switchStateFromWindow();
		savedWindow->decRefCount();
	}"""
    assert source.count(old) == 2, "Unexpected Movie event dispatch structure"
    p.write_text(source.replace(old, new))

PYOWNER
        ;;
    1|2|3)
        python3 - <<'PYSTONE'
from pathlib import Path
p = Path("engines/director/lingo/lingo-code.cpp")
s = p.read_text()
a = s.index("void LC::call(const Symbol &funcSym, int nargs, bool allowRetVal) {")
b = s.index("\nvoid LC::c_procret()", a)
body = s[a:b]
needle = "\tif (funcSym.type != HANDLER) {\n\t\tg_debugger->builtinHook(funcSym);"
trace = """	// JOTOFix stone_29 diagnostics: observe arguments before any builtin pops them.
	bool traceStone = false;
	bool traceGridRead = false;
	if (funcSym.name) {
		const Common::String &name = *funcSym.name;
		const auto &frames = g_lingo->_state->callstack;
		const bool gridCaller = !frames.empty() && frames.back()->sp.name
			&& frames.back()->sp.name->equalsIgnoreCase("setTilePos");
		const bool gridBuiltin = gridCaller &&
			(name.equalsIgnoreCase("getAt") || name.equalsIgnoreCase("setAt"));
		const bool moveCaller = !frames.empty() && frames.back()->sp.name &&
			(frames.back()->sp.name->equalsIgnoreCase("moveTileVert") || frames.back()->sp.name->equalsIgnoreCase("moveTileHoriz"));
		const bool moveBuiltin = moveCaller && (name.equalsIgnoreCase("count") || name.equalsIgnoreCase("return"));
		const bool movement = name.equalsIgnoreCase("moveTilePos")
			|| name.equalsIgnoreCase("setTilePos")
			|| name.equalsIgnoreCase("spriteToObj")
			|| name.equalsIgnoreCase("moveTileHoriz")
			|| name.equalsIgnoreCase("moveTileVert")
			|| name.equalsIgnoreCase("pressArrow")
			|| name.equalsIgnoreCase("doYourThing");
		if (gridBuiltin || movement || moveBuiltin) {
			Movie *movie = g_director->getCurrentMovie();
			traceStone = movie && movie->getArchive()
				&& movie->getArchive()->getPathName().toString(Common::Path::kNativeSeparator).hasSuffixIgnoreCase("stone_29.dxr");
		}
		if (traceStone) {
			traceGridRead = (gridBuiltin && name.equalsIgnoreCase("getAt")) || (moveBuiltin && name.equalsIgnoreCase("count"));
			const auto &stack = g_lingo->_state->stack;
			warning("JOTO stone29 call=%s caller=%s depth=%u argc=%d",
				name.c_str(), !frames.empty() && frames.back()->sp.name ? frames.back()->sp.name->c_str() : "<none>",
				(unsigned)frames.size(), nargs);
			if (nargs >= 0 && (unsigned)nargs <= stack.size()) {
				for (int i = 0; i < nargs; ++i) {
					Datum arg = stack[stack.size() - nargs + i];
					if (gridBuiltin && i == 0 && arg.type == ARRAY && arg.u.farr->arr.size() > 40)
						warning("JOTO stone29 arg[%d]=<grid array size=%u>", i, (unsigned)arg.u.farr->arr.size());
					else
						warning("JOTO stone29 arg[%d]=%s", i, arg.asString(true).c_str());
				}
			}
		}
	}
"""
if "JOTO stone29 call=" not in body:
    assert body.count(needle) == 1
    body = body.replace(needle, trace + needle)
    result = "\t\tuint stackSize = g_lingo->_state->stack.size();"
    assert body.count(result) == 1
    body = body.replace(result, result + """
		if (traceGridRead && stackSize == stackSizeBefore + 1) {
			Datum value = g_lingo->_state->stack.back();
			warning("JOTO stone29 %s result=%s", funcSym.name->c_str(), value.asString(true).c_str());
		}""")
    p.write_text(s[:a] + body + s[b:])

# Inspect movement frame disposal while its locals are still available.
p = Path("engines/director/lingo/lingo-code.cpp")
s = p.read_text()
a = s.index("void Lingo::popContext(bool aborting) {")
b = s.index("\n\tif (_state->stack.size()", a)
body = s[a:b]
needle = "\tCFrame *fp = callstack.back();"
trace = """
	if (fp->sp.name && (fp->sp.name->equalsIgnoreCase("moveTileVert") || fp->sp.name->equalsIgnoreCase("moveTileHoriz"))) {
		Movie *movie = g_director->getCurrentMovie();
		if (movie && movie->getArchive() && movie->getArchive()->getPathName().toString(Common::Path::kNativeSeparator).hasSuffixIgnoreCase("stone_29.dxr")) {
			warning("JOTO stone29 movement pop=%s aborting=%d pc=%u depth=%u",
				fp->sp.name->c_str(), aborting, (unsigned)_state->pc, (unsigned)callstack.size());
			if (_state->localVars) {
				const char *keys[] = {"pointList", "moveList", "newPoint", "nxtPoint", "i"};
				for (const char *key : keys) {
					if (_state->localVars->contains(key)) {
						Datum value = _state->localVars->getVal(key);
						warning("JOTO stone29 local %s=%s", key, value.asString(true).c_str());
					}
				}
			}
		}
	}"""
if "JOTO stone29 movement pop=" not in body:
    assert body.count(needle) == 1
    body = body.replace(needle, needle + trace)
    p.write_text(s[:a] + body + s[b:])

# Observe interpreter interruptions, including reentrant system event
# processing. Use snapshots only, never dereference a replaced state.
p = Path("engines/director/lingo/lingo.cpp")
s = p.read_text()
a = s.index("bool Lingo::execute(int targetFrame) {")
b = s.index("\nvoid Lingo::executeScript(", a)
body = s[a:b]
old = "\tuint lastUpdate = 0;"
new = old + """
	Movie *traceMovie = _vm->getCurrentMovie();
	const bool traceStone = traceMovie && traceMovie->getArchive() &&
		traceMovie->getArchive()->getPathName().toString(Common::Path::kNativeSeparator).hasSuffixIgnoreCase("stone_29.dxr");
	auto movementActive = [&]() {
		if (!traceStone)
			return false;
		for (auto *frame : _state->callstack) {
			if (frame->sp.name && (frame->sp.name->equalsIgnoreCase("moveTileVert") || frame->sp.name->equalsIgnoreCase("moveTileHoriz")))
				return true;
		}
		return false;
	};
	if (movementActive())
		warning("JOTO stone29 nested execute target=%d pc=%u depth=%u", targetFrame, (unsigned)_state->pc, (unsigned)_state->callstack.size());
"""
assert body.count(old) == 1
body = body.replace(old, new)
old = "\t\t\t_vm->processSysEvents();"
new = """			const bool observePoll = movementActive();
			LingoState *pollState = _state;
			const uint pollPC = _state->pc;
			const uint pollDepth = _state->callstack.size();
			_vm->processSysEvents();
			if (observePoll && (_state != pollState || _state->pc != pollPC || _state->callstack.size() != pollDepth || _abort || _freezeState || _playDone))
				warning("JOTO stone29 poll changed state=%d pc=%u->%u depth=%u->%u abort=%d freeze=%d playdone=%d",
					_state != pollState, pollPC, (unsigned)_state->pc, pollDepth, (unsigned)_state->callstack.size(),
					_abort, _freezeState, _playDone);"""
assert body.count(old) == 1
body = body.replace(old, new)
old = "\t\t_state->pc++;\n\t\t(*((*_state->script)[_state->pc - 1]))();"
new = """		const bool observeInstruction = movementActive();
		LingoState *instructionState = _state;
		const uint instructionDepth = _state->callstack.size();
		_state->pc++;
		(*((*_state->script)[_state->pc - 1]))();
		if (observeInstruction && (_abort || _freezeState || _playDone || _state != instructionState))
			warning("JOTO stone29 interpreter interrupted pc=%u depth=%u->%u stateChanged=%d abort=%d freeze=%d freezePlay=%d playdone=%d",
				current, instructionDepth, (unsigned)_state->callstack.size(), _state != instructionState,
				_abort, _freezeState, _freezePlay, _playDone);"""
assert body.count(old) == 1
body = body.replace(old, new)
p.write_text(s[:a] + body + s[b:])


# Trial 3: defer the periodic event dispatch while the original movement
# transaction is in progress. Do not drain/drop events or skip screen
# refresh, widget update or timing. Other movies remain unchanged.
import os
if os.environ.get("JOTOFIX_STONE29_TRACE") == "3":
    s = p.read_text()
    a = s.index("bool Lingo::execute(int targetFrame) {")
    b = s.index("\nvoid Lingo::executeScript(", a)
    body = s[a:b]
    old = "\tuint lastUpdate = 0;"
    assert body.count(old) == 1
    body = body.replace(old, old + "\n\tbool stonePollDeferred = false;")
    old = "\t\t\t_vm->processSysEvents();"
    new = """			if (!observePoll) {
				_vm->processSysEvents();
			} else if (!stonePollDeferred) {
				warning("JOTO stone29 periodic event dispatch deferred during movement");
				stonePollDeferred = true;
			}"""
    assert body.count(old) == 1
    body = body.replace(old, new)
    p.write_text(s[:a] + body + s[b:])

PYSTONE
        ;;
    *) echo "Invalid JOTOFIX_STONE29_TRACE value" >&2; exit 1 ;;
esac
# Keep debug info in the executable itself (no unpackaged .dwo files).
# The configure probe will reject the deliberately disabled DWARF packer.
sdl_major="${JOTOFIX_SDL_MAJOR:-2}"
sdl_options=()
case "$sdl_major" in
    2) ;;
    3)
        pkg-config --exists sdl3
        echo "Building with SDL3 $(pkg-config --modversion sdl3)"
        sdl_options+=(--prefer-sdl3)
        ;;
    *) echo "Unsupported SDL major version: $sdl_major" >&2; exit 1 ;;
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
exec /mingw64/bin/pkgconf.exe --static "$@"
PKGCONF
    chmod +x "$pkgconf_wrapper/pkg-config"
    export PATH="$pkgconf_wrapper:$PATH"
    echo "Static dependency flags:"
    pkg-config --libs freetype2 libpng sdl3
fi
DWP=false ./configure "${sdl_options[@]}" --disable-all-engines --enable-engine-static=director \
    --disable-detection-full --enable-gif --disable-mikmod \
    --disable-cloud --disable-libcurl --disable-eventrecorder --disable-tts \
    --disable-mt32emu --disable-lua --disable-nuked-opl --disable-discord \
    --disable-sdlnet --enable-debug --enable-optimizations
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
        if [[ "$(uname -s)" != Linux || "${JOTOFIX_INTEGRATED:-0}" != 1 || "${JOTOFIX_OPTIMIZE_SIZE:-0}" != 1 ]]; then
            echo "C++ LTO experiment requires integrated Linux and -Os" >&2
            exit 1
        fi
        cat >> config.mk <<'JOTO_LTO_FLAGS'

# JOTOFix experimental C++ LTO, with bounded parallelism
CXXFLAGS += -flto=2
LDFLAGS += -Os -flto=2
JOTO_LTO_FLAGS
        echo "JOTOFix C++ LTO enabled: -flto=2 (link -Os)"
        ;;
    *) echo "Invalid JOTOFIX_CPP_LTO value" >&2; exit 1 ;;
esac
# Opt-in removal of duplicate Win32 resources. Keep all six Rust assets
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

# Six assets are restored by the launcher; CJK fonts are omitted as on Linux.
rc = Path("dists/scummvm.rc")
data = Path("dists/engine-data")
for file, names in [
    (rc, ["scummremastered.zip", "gui-icons.dat", "translations.dat"]),
    (data / "engine_data_core.mk", ["classicmacfonts.dat", "macgui.dat"]),
    (data / "engine_data.mk", ["fonts.dat"]),
    (data / "engine_data_big.mk", ["fonts-cjk.dat"]),
]:
    source = file.read_text()
    for name in names:
        if file == rc:
            pattern = r"(?m)^" + re.escape(name) + r'[ \t]+FILE[ \t]+"([^"\n]+)"[ \t]*$'
        else:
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
            export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER="$(cygpath -m /mingw64/bin/gcc.exe)"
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
    # Use the icon from the user's own original game executable at runtime.
    cp "$root/engine/jotofix-icon.inc" backends/platform/sdl/jotofix-icon.inc
    python3 - "$platform" <<'PYICON'
from pathlib import Path
import sys
p = Path("backends/platform/sdl/sdl-window.cpp")
s = p.read_text()
include = '#include "icons/scummvm.xpm"'
if '#include "backends/platform/sdl/jotofix-icon.inc"' not in s:
    assert s.count(include) == 1
    s = s.replace(include, include + '\n#include "backends/platform/sdl/jotofix-icon.inc"')
    entry = "void SdlWindow::setupIcon() {"
    assert s.count(entry) == 1
    s = s.replace(entry, entry + """
#if SDL_VERSION_ATLEAST(3, 0, 0)
    if (setupJotoOriginalIcon(_window))
        return;
#endif""")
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
PYICON
    # Cargo reports the platform-specific native dependencies of the staticlib.
    # Use a distinct target directory to avoid mixing standalone and integrated builds.
    # Reuse the engine's existing zlib dependency; do not silently disable it.
    grep -Eq '^#define[[:space:]]+USE_ZLIB([[:space:]]|$)' config.h
    packed_translations="$root/build/packed-assets/translations.zlib"
    python3 "$root/tools/pack-translations.py" "$source_dir/gui/themes/translations.dat" "$packed_translations"
    export JOTOFIX_PACKED_TRANSLATIONS="$packed_translations"
    export JOTOFIX_ENGINE_SOURCE="$source_dir"
    export CARGO_TARGET_DIR="$rust_target_dir"
    if [[ "$platform" == windows ]]; then
        export JOTOFIX_ENGINE_SOURCE="$(cygpath -m "$source_dir")"
        export JOTOFIX_PACKED_TRANSLATIONS="$(cygpath -m "$packed_translations")"
        export CARGO_TARGET_DIR="$(cygpath -m "$rust_target_dir")"
    fi
    (cd "$root" && cargo +stable test "${rust_target[@]}" --locked --offline --release --lib --features integrated)
    rust_output="$(cd "$root" && cargo +stable rustc "${rust_target[@]}" --locked --offline --release --lib --features integrated -- --print native-static-libs 2>&1)" || { echo "$rust_output" >&2; exit 1; }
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
       gui/themes/translations.dat gui/themes/gui-icons.dat gui/themes/scummremastered.zip \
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
