"""Public web pages served next to the API (home page, privacy policy, terms, copyright)."""

import re
import uuid
from html import escape
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import PlaylistCover
from app.db.session import get_session
from app.services.starter_playlists import starter_cover_path

router = APIRouter(tags=["site"], include_in_schema=False)

LAST_UPDATED = "21 December 2026"

_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mimic Privacy Policy</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#000;color:#fff;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
font-size:17px;line-height:1.6}
main{max-width:680px;margin:0 auto;padding:40px 20px 64px}
.brand{font-weight:800;font-size:22px;letter-spacing:-.3px;border:1px solid #fff;display:inline-block;padding:6px 12px}
h1{font-size:34px;line-height:1.15;letter-spacing:-.5px;margin:32px 0 6px}
h2{font-size:21px;margin:40px 0 10px;padding-top:20px;border-top:1px solid #333}
h3{font-size:16px;margin:20px 0 6px;color:#1db954}
p,ul,ol{margin:0 0 14px;color:#d5d5d5}
ul,ol{padding-left:22px}
li{margin-bottom:6px}
strong{color:#fff}
a{color:#1db954}
.muted{color:#888;font-size:15px}
.box{border:1px solid #fff;padding:16px 18px;margin:16px 0}
.box p:last-child,.box ol:last-child{margin-bottom:0}
</style>
</head>
<body>
<main>
<span class="brand">Mimic</span>
<h1>Privacy Policy</h1>
<p class="muted">Last updated: __UPDATED__</p>

<p>Mimic helps you learn languages from song lyrics. This page explains what the app
collects, why, and how to delete it. __CONTACT__</p>

<h2>What we collect</h2>
<h3>From Spotify, when you sign in</h3>
<ul>
<li>Your Spotify user ID, display name, email address, country and subscription type.</li>
<li>Your playlists and saved songs: names, track titles, artists and cover images.</li>
<li>Access tokens that let the app read your playlists, follow a starter playlist you
choose, and start playback when you ask it to. Tokens are stored encrypted.</li>
</ul>
<h3>From Apple, when you sign in with Apple</h3>
<ul>
<li>Your Apple user ID, and your name and email address if you choose to share them.</li>
<li>If you connect Apple Music: your playlists and library songs (names, artists and
cover images), and an access token that lets the app read them. The token is stored
encrypted. Mimic never changes your library.</li>
</ul>
<h3>From Google, when you sign in with Google</h3>
<ul>
<li>Your Google account ID, name and email address.</li>
<li>Your YouTube and YouTube Music playlists and liked songs (video titles, channel names
and thumbnails), and access tokens that let the app read them. Access is read-only and the
tokens are stored encrypted.</li>
</ul>
<h3>What you create in the app</h3>
<ul>
<li>Flashcards (the word or phrase, meaning, example line and notes), your review
history, streak, daily settings and chosen study language.</li>
<li>Feedback you send from Settings, and reports you send that a card is wrong (the card's
text and your note).</li>
<li>Playlists you make in Mimic, and a cover picture if you upload one for them.</li>
<li>If you tick the box for it, Mimic adds a playlist you made to your own Spotify, Apple Music
or YouTube Music library. Mimic never changes or removes anything else there.</li>
<li>The days on which you open the app, used to unlock rewards.</li>
</ul>
<p>We do not collect your location, contacts, photos, microphone audio or advertising
identifiers. Saving a wallpaper writes one image to your photo gallery and reads
nothing from it.</p>

<h2>How we use it</h2>
<p>Only to run the app: showing your songs, translating lyrics, scheduling flashcard
reviews and keeping your progress. We do not sell your data and we do not use it for
advertising.</p>

<h2>Who else receives data</h2>
<p>To provide its features, the app's server sends limited data to:</p>
<ul>
<li><strong>Spotify</strong>: to sign you in, read your playlists and control playback.</li>
<li><strong>Apple</strong>: to sign you in and read your Apple Music library.</li>
<li><strong>Google and YouTube</strong>: to sign you in, read your playlists and play songs
in the YouTube player. Mimic uses YouTube API Services; by using them you also agree to the
<a href="https://www.youtube.com/t/terms">YouTube Terms of Service</a>, and the
<a href="https://policies.google.com/privacy">Google Privacy Policy</a> applies.</li>
<li><strong>DeepL</strong>, or <strong>MyMemory</strong> when DeepL is unavailable: lyric
lines and words, for translation. No account details are sent.</li>
<li><strong>LRCLIB</strong>: song title and artist, to find lyrics.</li>
<li><strong>Jisho and Wiktionary</strong>: a word, to look up its meaning.</li>
<li><strong>Railway</strong>: hosts the server and database.</li>
</ul>
<p>Data is sent over encrypted connections.</p>

<h2 id="delete">Deleting your account and data</h2>
<p>Your data is kept while your account exists. You can delete it at any time:</p>
<div class="box">
<ol>
<li>Open Mimic and go to <strong>Settings</strong>.</li>
<li>Tap <strong>Delete my account</strong>.</li>
<li>Confirm.</li>
</ol>
</div>
<p>This permanently removes your profile, playlists, flashcards, review history and
streak. A reason you choose to give when deleting, and reports you sent that a card is wrong,
are kept without any link to you.</p>
<p>__DELETE_HELP__You can also disconnect Mimic from your Spotify account at
<a href="https://www.spotify.com/account/apps/">spotify.com/account/apps</a>, or from
Apple in your Apple Account settings under "Sign in with Apple", or from Google at
<a href="https://myaccount.google.com/permissions">myaccount.google.com/permissions</a>.</p>

<h2>Children</h2>
<p>Mimic is not directed at children under 13.</p>

<h2>Lyrics and copyright</h2>
<p>Where the lyrics, translations and word meanings come from, and how a rights holder can
ask for lyrics to be removed, is on the <a href="/copyright">credits and copyright page</a>.</p>

<h2>Changes</h2>
<p>We will update this page if the policy changes.</p>
<p class="muted"><a href="/">Home</a> · <a href="/terms">Terms of service</a></p>
</main>
</body>
</html>
"""


def render_privacy_page(support_email: str | None) -> str:
    email = (support_email or "").strip()
    if email:
        link = f'<a href="mailto:{escape(email, quote=True)}">{escape(email)}</a>'
        contact = f"Questions: {link}."
        delete_help = f"If you cannot open the app, email {link} and we will delete it for you. "
    else:
        contact = "Questions can be sent from <strong>Settings → Feedback</strong> in the app."
        delete_help = ""
    return (
        _PAGE.replace("__UPDATED__", LAST_UPDATED)
        .replace("__CONTACT__", contact)
        .replace("__DELETE_HELP__", delete_help)
    )


@router.api_route("/privacy", methods=["GET", "HEAD"], response_class=HTMLResponse)
def privacy_policy() -> HTMLResponse:
    return HTMLResponse(render_privacy_page(get_settings().support_email))


_YOUTUBE_PLAYER_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>Mimic player</title>
<style>
html,body{margin:0;height:100%;background:#000;overflow:hidden}
#player{position:absolute;inset:0;width:100%;height:100%}
</style>
</head>
<body>
<div id="player"></div>
<script>
// The app drives this page: mimicPlay(videoId, seconds, nonce) and mimicPause().
// Everything the player does is reported back so the app knows when a line really started.
var player = null, ready = false, pending = null, currentId = null, nonce = 0;
function report(message) {
  if (window.ReactNativeWebView) {
    window.ReactNativeWebView.postMessage(JSON.stringify(message));
  }
}
var watcher = null;
function start(request) {
  nonce = request.nonce;
  if (currentId === request.id) {
    player.seekTo(request.seconds, true);
    player.playVideo();
  } else {
    currentId = request.id;
    player.loadVideoById({ videoId: request.id, startSeconds: request.seconds });
  }
  // Jumping inside a video that is already playing does not always change the player's
  // state, so also look for "playing" directly and report it for this request.
  if (watcher) { clearInterval(watcher); }
  var checks = 0;
  watcher = setInterval(function () {
    checks += 1;
    if (player.getPlayerState && player.getPlayerState() === 1) {
      clearInterval(watcher); watcher = null;
      report({ type: "state", state: 1, nonce: request.nonce });
    } else if (checks > 150) {
      clearInterval(watcher); watcher = null;
    }
  }, 100);
}
// Where the video is, four times a second, so the app can light up the line being sung.
setInterval(function () {
  if (ready && currentId && player.getCurrentTime) {
    report({ type: "time", seconds: player.getCurrentTime(), playing: player.getPlayerState() === 1 });
  }
}, 250);
window.mimicPlay = function (id, seconds, requestNonce) {
  var request = { id: id, seconds: seconds, nonce: requestNonce };
  if (ready) { start(request); } else { pending = request; }
};
window.mimicPause = function () {
  pending = null;
  if (ready) { player.pauseVideo(); }
};
function onYouTubeIframeAPIReady() {
  player = new YT.Player("player", {
    width: "100%",
    height: "100%",
    playerVars: { playsinline: 1, rel: 0, controls: 1, fs: 0 },
    events: {
      onReady: function () {
        ready = true;
        report({ type: "ready" });
        if (pending) { var request = pending; pending = null; start(request); }
      },
      onStateChange: function (event) { report({ type: "state", state: event.data, nonce: nonce }); },
      onError: function (event) { report({ type: "error", code: event.data, nonce: nonce }); }
    }
  });
}
</script>
<script src="https://www.youtube.com/iframe_api"></script>
</body>
</html>
"""


@router.get("/player/youtube", response_class=HTMLResponse)
def youtube_player_page() -> HTMLResponse:
    """The YouTube player the app shows when a line of a YouTube Music song is played."""
    return HTMLResponse(_YOUTUBE_PLAYER_PAGE, headers={"Cache-Control": "public, max-age=300"})


_APPLE_MUSIC_PLAYER_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mimic Apple Music player</title>
<style>html,body{margin:0;background:#000}</style>
</head>
<body>
<script>
// The app drives this page: mimicConfigure(developerToken, userToken, explicitAllowed), then
// mimicPlay(songId, seconds, nonce) and mimicPause(). It has nothing to show: it only plays.
var music = null, kitLoaded = false, tokens = null, configuring = null;
var currentId = null, watcher = null;
function report(message) {
  if (window.ReactNativeWebView) {
    window.ReactNativeWebView.postMessage(JSON.stringify(message));
  }
}
function configure() {
  if (music) { return Promise.resolve(music); }
  if (!kitLoaded || !tokens) { return Promise.reject(new Error("not_ready")); }
  if (!configuring) {
    configuring = MusicKit.configure({
      developerToken: tokens.developer,
      app: { name: "Mimic", build: "1.0.0" }
    }).then(function () {
      music = MusicKit.getInstance();
      music.musicUserToken = tokens.user;
      // This page never sees Apple's sign-in window, so the player does not know whether the
      // account plays songs marked explicit and guesses by country. Tell it what Apple said
      // when the account was connected; when that is not known the guess stands.
      if (typeof tokens.explicitAllowed === "boolean") {
        try { music.restrictedEnabled = !tokens.explicitAllowed; } catch (error) {}
      }
      music.addEventListener("mediaPlaybackError", function (event) {
        report({ type: "error", reason: "playback", detail: String((event && (event.name || event.message)) || "") });
      });
      music.addEventListener("drmUnsupported", function () {
        report({ type: "error", reason: "protected" });
      });
      return music;
    });
  }
  return configuring;
}
document.addEventListener("musickitloaded", function () {
  kitLoaded = true;
  report({ type: "loaded" });
});
// Where the song is, four times a second, so the app can light up the line being sung.
setInterval(function () {
  if (music && currentId) {
    report({ type: "time", seconds: music.currentPlaybackTime, playing: music.playbackState === 2 });
  }
}, 250);
window.mimicConfigure = function (developerToken, userToken, explicitAllowed) {
  tokens = { developer: developerToken, user: userToken, explicitAllowed: explicitAllowed };
};
window.mimicPlay = function (songId, seconds, nonce) {
  if (watcher) { clearInterval(watcher); watcher = null; }
  configure().then(function (player) {
    var queued = currentId === songId && player.nowPlayingItem
      ? Promise.resolve()
      : player.setQueue({ song: songId, startPlaying: false }).then(function () { currentId = songId; });
    return queued
      .then(function () { return player.play(); })
      .then(function () { return player.seekToTime(seconds); })
      .then(function () {
        if (player.previewOnly) {
          // Only the 30 second sample is available: no subscription, or protected playback
          // is not possible in this view. A line cannot be found in a sample.
          player.pause();
          report({ type: "error", reason: "preview", nonce: nonce });
          return;
        }
        var checks = 0;
        watcher = setInterval(function () {
          checks += 1;
          if (player.playbackState === 2) {
            clearInterval(watcher); watcher = null;
            report({ type: "started", nonce: nonce });
          } else if (checks > 150) {
            clearInterval(watcher); watcher = null;
          }
        }, 100);
      });
  }).catch(function (error) {
    report({ type: "error", reason: "failed", nonce: nonce, detail: String((error && (error.errorCode || error.name || error.message)) || error) });
  });
};
window.mimicPause = function () {
  if (watcher) { clearInterval(watcher); watcher = null; }
  if (music) { music.pause(); }
};
</script>
<script src="https://js-cdn.music.apple.com/musickit/v3/musickit.js" async></script>
</body>
</html>
"""


@router.get("/player/apple-music", response_class=HTMLResponse)
def apple_music_player_page() -> HTMLResponse:
    """The hidden Apple Music player the app uses to play a line of an Apple Music song."""
    return HTMLResponse(_APPLE_MUSIC_PLAYER_PAGE, headers={"Cache-Control": "public, max-age=300"})


@router.get("/starter-covers/{language}.jpg")
def starter_cover(language: str) -> FileResponse:
    """The cover picture of a language's starter playlist."""
    path = starter_cover_path(language)
    if path is None:
        raise HTTPException(status_code=404, detail="No cover for this language")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@router.get("/playlist-covers/{cover_id}.jpg")
async def playlist_cover(
    cover_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """A cover someone uploaded for a playlist they made in Mimic."""
    cover = await session.get(PlaylistCover, cover_id)
    if cover is None:
        raise HTTPException(status_code=404, detail="No such cover")
    return Response(
        content=cover.data,
        media_type=cover.content_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )


_COPYRIGHT_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mimic: credits and copyright</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#000;color:#fff;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
font-size:17px;line-height:1.6}
main{max-width:680px;margin:0 auto;padding:40px 20px 64px}
.brand{font-weight:800;font-size:22px;letter-spacing:-.3px;border:1px solid #fff;display:inline-block;padding:6px 12px}
h1{font-size:34px;line-height:1.15;letter-spacing:-.5px;margin:32px 0 6px}
h2{font-size:21px;margin:40px 0 10px;padding-top:20px;border-top:1px solid #333}
p,ul,ol{margin:0 0 14px;color:#d5d5d5}
ul,ol{padding-left:22px}
li{margin-bottom:6px}
strong{color:#fff}
a{color:#1db954}
.muted{color:#888;font-size:15px}
.box{border:1px solid #fff;padding:16px 18px;margin:16px 0}
.box p:last-child,.box ol:last-child{margin-bottom:0}
</style>
</head>
<body>
<main>
<span class="brand">Mimic</span>
<h1>Credits and copyright</h1>
<p class="muted">Last updated: __UPDATED__</p>

<p>Mimic is a study tool: it shows the lyrics of songs you already listen to, with
translations and word meanings, so you can learn the language they are sung in. Song lyrics
belong to their writers and publishers. Mimic does not claim any rights in them.</p>

<h2>Where things come from</h2>
<ul>
<li><strong>Lyrics</strong>: <a href="https://lrclib.net">LRCLIB</a>, a community lyrics
database.</li>
<li><strong>Translations</strong>: made by machine, with DeepL or MyMemory. They are a study
aid and may be wrong.</li>
<li><strong>Word meanings and word types</strong>:
<a href="https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project">JMdict</a>,
<a href="https://www.edrdg.org/wiki/index.php/KANJIDIC_Project">KANJIDIC</a> and
<a href="https://jisho.org">Jisho</a> for Japanese,
<a href="https://www.mdbg.net/chinese/dictionary?page=cc-cedict">CC-CEDICT</a>
for Chinese, and <a href="https://en.wiktionary.org">Wiktionary</a> for other languages,
partly from the machine-readable edition made by
<a href="https://kaikki.org">Wiktextract</a> (Tatu Ylonen).
JMdict and KANJIDIC are the property of the
<a href="https://www.edrdg.org/">Electronic Dictionary Research and Development Group</a>
and are used in conformance with the Group's
<a href="https://www.edrdg.org/edrdg/licence.html">licence</a>. They, Wiktionary and
CC-CEDICT text are used under the
<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a> licence.</li>
<li><strong>Music</strong>: played by YouTube, Apple Music or Spotify with your own account.
Mimic stores no music.</li>
</ul>

<h2 id="takedown">For rights holders</h2>
<p>If you own or represent the rights in a song and want its lyrics removed from Mimic,
tell us and we will remove them.</p>
<div class="box">
<p>__CONTACT__</p>
<p>Please include:</p>
<ol>
<li>Your name, and who you represent.</li>
<li>The song or songs: title and artist. To cover a whole catalogue, name the artist.</li>
<li>A statement that you are the rights holder or are authorised to act for them.</li>
</ol>
</div>
<p>We act on valid requests promptly, normally within a few days. Removed lyrics are
cleared from Mimic's server and are not fetched again, for any user.</p>

<h2>Not affiliated</h2>
<p>Mimic is an independent app. It is not affiliated with or endorsed by YouTube, Apple,
Spotify, LRCLIB, DeepL, Jisho or Wiktionary.</p>

<p class="muted"><a href="/privacy">Privacy policy</a></p>
</main>
</body>
</html>
"""


def render_copyright_page(support_email: str | None) -> str:
    email = (support_email or "").strip()
    if email:
        link = f'<a href="mailto:{escape(email, quote=True)}">{escape(email)}</a>'
        contact = f"Write to {link}."
    else:
        contact = "Write to the developer contact address shown on Mimic's Google Play listing."
    return _COPYRIGHT_PAGE.replace("__UPDATED__", "5 December 2026").replace("__CONTACT__", contact)


@router.api_route("/copyright", methods=["GET", "HEAD"], response_class=HTMLResponse)
def copyright_page() -> HTMLResponse:
    return HTMLResponse(render_copyright_page(get_settings().support_email))

_STYLE = """<style>
*{box-sizing:border-box}
body{margin:0;background:#000;color:#fff;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
font-size:17px;line-height:1.6}
main{max-width:680px;margin:0 auto;padding:40px 20px 64px}
.brand{font-weight:800;font-size:22px;letter-spacing:-.3px;border:1px solid #fff;display:inline-block;padding:6px 12px}
h1{font-size:34px;line-height:1.15;letter-spacing:-.5px;margin:32px 0 6px}
h2{font-size:21px;margin:40px 0 10px;padding-top:20px;border-top:1px solid #333}
h3{font-size:16px;margin:20px 0 6px;color:#1db954}
p,ul,ol{margin:0 0 14px;color:#d5d5d5}
ul,ol{padding-left:22px}
li{margin-bottom:6px}
strong{color:#fff}
a{color:#1db954}
.muted{color:#888;font-size:15px}
.box{border:1px solid #fff;padding:16px 18px;margin:16px 0}
.box p:last-child,.box ol:last-child{margin-bottom:0}
</style>"""

_FOOTER = (
    '<p class="muted"><a href="/">Home</a> · <a href="/privacy">Privacy policy</a> · '
    '<a href="/terms">Terms of service</a> · <a href="/copyright">Credits and copyright</a></p>'
)


def _page(title: str, body: str, *, head: str = "") -> str:
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(title)}</title>\n{head}{_STYLE}\n</head>\n<body>\n<main>\n"
        f'<span class="brand">Mimic</span>\n{body}\n{_FOOTER}\n</main>\n</body>\n</html>\n'
    )


def _contact_link(support_email: str | None) -> str | None:
    email = (support_email or "").strip()
    return f'<a href="mailto:{escape(email, quote=True)}">{escape(email)}</a>' if email else None


_HOME_BODY = """<h1>Learn a language from the songs you love</h1>
<p>Mimic is a language-learning app for Android and iPhone. It turns your own playlists into
lessons: you read the lyrics of a song with a translation next to each line, tap any word to
see what it means, and save words and phrases as flashcards to review a few minutes a day.</p>

<h2>What you can do in Mimic</h2>
<ul>
<li><strong>Read lyrics with translations</strong> for the songs in your playlists, line by line.</li>
<li><strong>Tap a word</strong> to see its meaning, how it is read, and the line it is sung in.</li>
<li><strong>Make flashcards</strong> from words and phrases, and review them on a daily schedule.</li>
<li><strong>Browse a dictionary</strong> of the words that come up most in your songs.</li>
<li><strong>Get a playlist made for you</strong> in the language you are learning, by style and level.</li>
</ul>
<p>Mimic supports 20 languages, among them Japanese, Korean, Chinese, Spanish, French, German,
Italian and Portuguese.</p>

<h2>Signing in, and what Mimic reads</h2>
<p>You sign in with Google, Apple or Spotify. Mimic asks for access to your music library for
one purpose: to show your playlists and songs inside the app so you can study their lyrics.</p>
<ul>
<li><strong>Google and YouTube:</strong> your name and email address to create your account,
and read-only access to your YouTube and YouTube Music playlists and liked songs. If you ask
Mimic to save a playlist it made for you, it adds that one playlist to your library.</li>
<li><strong>Apple Music:</strong> your playlists and library songs.</li>
<li><strong>Spotify:</strong> your playlists and saved songs, and playback control when you
press play.</li>
</ul>
<p>Mimic does not sell your data or use it for advertising, and you can delete your account
and everything in it from Settings at any time. The details are in the
<a href="/privacy">privacy policy</a>.</p>

<h2>Contact</h2>
<p>__CONTACT__</p>
"""

_TERMS_BODY = """<h1>Terms of Service</h1>
<p class="muted">Last updated: __UPDATED__</p>

<p>These terms apply when you use the Mimic app and this website. By using Mimic you agree
to them. If you do not agree, please do not use the app.</p>

<h2>What Mimic is</h2>
<p>Mimic is an app for learning languages from song lyrics. It shows lyrics, translations and
word meanings for songs in your music library and lets you make flashcards from them.</p>

<h2>Your account</h2>
<ul>
<li>You sign in with a Google, Apple or Spotify account. You are responsible for keeping
that account secure.</li>
<li>You must be at least 13 years old to use Mimic.</li>
<li>You can delete your account at any time from <strong>Settings</strong> in the app. How your
data is handled is described in the <a href="/privacy">privacy policy</a>.</li>
</ul>

<h2>Music services</h2>
<p>Mimic does not provide music. Songs are played by YouTube, Apple Music or Spotify, and you
need your own account with them, in some cases a paid one. Your use of those services is
governed by their own terms, including the
<a href="https://www.youtube.com/t/terms">YouTube Terms of Service</a>. Mimic is not affiliated
with or endorsed by YouTube, Google, Apple or Spotify.</p>

<h2>Acceptable use</h2>
<p>You agree not to:</p>
<ul>
<li>copy, collect or redistribute lyrics, translations or other content from Mimic in bulk;</li>
<li>try to break, overload or get around the security of the app or its server;</li>
<li>use Mimic for anything unlawful.</li>
</ul>

<h2>Content</h2>
<p>Lyrics belong to their songwriters and publishers. Mimic shows them for personal study
only. Where lyrics, translations and word meanings come from, and how a rights holder can ask
for lyrics to be removed, is on the <a href="/copyright">credits and copyright page</a>.</p>
<p>Flashcards and notes you create are yours. You give Mimic permission to store them so the
app can show them to you.</p>
<p>Translations and word meanings are produced automatically and can be wrong. Do not rely on
them where a mistake would matter.</p>

<h2>Availability and changes</h2>
<p>Mimic is provided as it is. We work to keep it running, but we do not promise that it will
always be available or free of errors, and features may change or be removed. We may suspend
an account that breaks these terms.</p>

<h2>Liability</h2>
<p>As far as the law allows, Mimic is not liable for indirect or consequential loss arising
from your use of the app. Nothing in these terms limits rights you have as a consumer under
the law of the country where you live.</p>

<h2>Changes to these terms</h2>
<p>We may update these terms. The date at the top shows when they last changed. If you keep
using Mimic after a change, the new terms apply.</p>

<h2>Governing law</h2>
<p>These terms are governed by the laws of Norway.</p>

<h2>Contact</h2>
<p>__CONTACT__</p>
"""

TERMS_UPDATED = "20 December 2026"


def _site_verification_code(raw: str | None) -> str | None:
    """The code alone, whether the variable holds the code or the whole tag Google shows."""
    value = (raw or "").strip()
    found = re.search(r'content="([^"]+)"', value)
    if found:
        value = found.group(1)
    return value if re.fullmatch(r"[A-Za-z0-9_-]{10,100}", value) else None


def render_home_page(support_email: str | None, site_verification: str | None = None) -> str:
    link = _contact_link(support_email)
    contact = f"Questions or feedback: {link}." if link else "Send feedback from <strong>Settings</strong> in the app."
    code = _site_verification_code(site_verification)
    head = f'<meta name="google-site-verification" content="{code}">\n' if code else ""
    head += (
        '<meta name="description" content="Mimic is a language-learning app that teaches through '
        'the lyrics of the songs in your own playlists.">\n'
    )
    return _page(
        "Mimic: learn a language from the songs you love",
        _HOME_BODY.replace("__CONTACT__", contact),
        head=head,
    )


def render_terms_page(support_email: str | None) -> str:
    link = _contact_link(support_email)
    contact = f"Questions about these terms: {link}." if link else "Send questions from <strong>Settings</strong> in the app."
    body = _TERMS_BODY.replace("__UPDATED__", TERMS_UPDATED).replace("__CONTACT__", contact)
    return _page("Mimic Terms of Service", body)


@router.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
def home_page() -> HTMLResponse:
    settings = get_settings()
    return HTMLResponse(render_home_page(settings.support_email, settings.google_site_verification))


@router.api_route("/terms", methods=["GET", "HEAD"], response_class=HTMLResponse)
def terms_page() -> HTMLResponse:
    return HTMLResponse(render_terms_page(get_settings().support_email))


@router.api_route("/robots.txt", methods=["GET", "HEAD"])
def robots() -> Response:
    # The pages are public; everything else on this address is the app's API.
    return Response("User-agent: *\nAllow: /\nDisallow: /reports\n", media_type="text/plain")
