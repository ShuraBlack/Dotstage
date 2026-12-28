import asyncio
import io

import pytest
from PIL import Image
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin.media import (
    hms_ms,
    mpd_query,
    mpd_values,
    parse_jellyfin,
    parse_lastfm,
    parse_mpd,
    parse_plex,
    parse_sonos,
)
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

IDLE = ({"is_playing": False, "title": "", "artist": "", "track_id": ""}, "")

# documented answer formats: api.jellyfin.org (GET /Sessions), Plex /status/sessions with
# Accept: application/json, last.fm/api/show/user.getRecentTracks, mpd.readthedocs.io/en/latest/protocol.html,
# Sonos AVTransport (UPnP AV) as seen on S1/S2 speakers
JELLYFIN = [
    {"Id": "a1", "UserName": "kid", "DeviceName": "TV"},  # idle session
    {"Id": "b2", "UserName": "Ronny", "DeviceName": "Web",
     "PlayState": {"PositionTicks": 615_000_000, "IsPaused": False, "CanSeek": True},
     "NowPlayingItem": {"Name": "Teardrop", "Id": "f1e2", "RunTimeTicks": 3_310_000_000, "Type": "Audio",
                        "Album": "Mezzanine", "AlbumId": "alb9", "AlbumArtist": "Massive Attack",
                        "Artists": ["Massive Attack", "Elizabeth Fraser"], "ImageTags": {}}},
]
PLEX = {"MediaContainer": {"size": 1, "Metadata": [{
    "ratingKey": "4711", "type": "track", "title": "Windowlicker", "grandparentTitle": "Aphex Twin",
    "parentTitle": "Windowlicker", "duration": 367000, "viewOffset": 12000,
    "thumb": "/library/metadata/4710/thumb/1700000000", "Player": {"state": "paused", "title": "Plexamp"},
    "User": {"id": "1", "title": "ronny"}}]}}
LASTFM = {"recenttracks": {"track": [
    {"artist": {"mbid": "", "#text": "Daft Punk"}, "streamable": "0", "mbid": "",
     "image": [{"size": "small", "#text": "https://lastfm.freetls.fastly.net/i/u/34s/a.png"},
               {"size": "medium", "#text": "https://lastfm.freetls.fastly.net/i/u/64s/a.png"},
               {"size": "large", "#text": "https://lastfm.freetls.fastly.net/i/u/174s/a.png"}],
     "album": {"mbid": "", "#text": "Discovery"}, "name": "Digital Love", "@attr": {"nowplaying": "true"},
     "url": "https://www.last.fm/music/Daft+Punk/_/Digital+Love"},
    {"artist": {"mbid": "", "#text": "Air"}, "name": "La femme d'argent", "album": {"#text": "Moon Safari"},
     "date": {"uts": "1765000000", "#text": "06 Dec 2026, 10:00"}},
], "@attr": {"user": "rj", "page": "1", "perPage": "1", "totalPages": "9", "total": "9"}}}
MPD_SONG = ("file: music/Boards of Canada/Roygbiv.flac\nLast-Modified: 2024-01-01T10:00:00Z\n"
            "Artist: Boards of Canada\nArtist: second artist\nAlbum: Music Has the Right to Children\n"
            "Title: Roygbiv\nTime: 151\nduration: 150.694\nPos: 3\nId: 42\n")
MPD_STATUS = ("volume: 80\nrepeat: 0\nrandom: 0\nsingle: 0\nconsume: 0\nplaylist: 7\nplaylistlength: 12\n"
              "state: play\nsong: 3\nsongid: 42\ntime: 37:151\nelapsed: 37.214\nbitrate: 948\n"
              "duration: 150.694\naudio: 44100:16:2\n")
DIDL = ('<DIDL-Lite xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/" '
        'xmlns:r="urn:schemas-rinconnetworks-com:metadata-1-0/" '
        'xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/"><item id="-1" parentID="-1" restricted="true">'
        '<res protocolInfo="sonos.com-spotify:*:audio/x-spotify:*" duration="0:04:05">x-sonos-spotify:abc</res>'
        '<r:streamContent></r:streamContent><upnp:albumArtURI>/getaa?s=1&amp;u=x-sonos-spotify%3aabc'
        '</upnp:albumArtURI><dc:title>Heroes &amp; Villains</dc:title>'
        '<upnp:class>object.item.audioItem.musicTrack</upnp:class><dc:creator>Metro Boomin</dc:creator>'
        '<upnp:album>Heroes &amp; Villains</upnp:album></item></DIDL-Lite>')


def soap(body: str) -> str:
    return ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>' + body
            + '</s:Body></s:Envelope>')


def position(meta: str) -> str:
    escaped = meta.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return soap('<u:GetPositionInfoResponse xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">'
                '<Track>1</Track><TrackDuration>0:04:05</TrackDuration>'
                f'<TrackMetaData>{escaped}</TrackMetaData><TrackURI>x-sonos-spotify:abc</TrackURI>'
                '<RelTime>0:01:02</RelTime><AbsTime>NOT_IMPLEMENTED</AbsTime>'
                '<RelCount>2147483647</RelCount><AbsCount>2147483647</AbsCount></u:GetPositionInfoResponse>')


def transport(state: str) -> str:
    return soap('<u:GetTransportInfoResponse xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">'
                f'<CurrentTransportState>{state}</CurrentTransportState>'
                '<CurrentTransportStatus>OK</CurrentTransportStatus><CurrentSpeed>1</CurrentSpeed>'
                '</u:GetTransportInfoResponse>')


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["media"].loaded, app.mods.mods["media"].error
    return app


def test_parse_jellyfin():
    values = {"is_playing": True, "title": "Teardrop", "artist": "Massive Attack, Elizabeth Fraser",
              "album": "Mezzanine", "progress_ms": 61500, "duration_ms": 331000, "track_id": "f1e2"}
    assert parse_jellyfin(JELLYFIN) == (values, "/Items/alb9/Images/Primary?maxHeight=64")  # album picture
    assert parse_jellyfin(JELLYFIN, "ronny")[0]["title"] == "Teardrop"
    assert parse_jellyfin(JELLYFIN, "kid") == IDLE
    assert parse_jellyfin([]) == IDLE


def test_parse_plex():
    values, cover = parse_plex(PLEX)
    assert values == {"is_playing": False, "title": "Windowlicker", "artist": "Aphex Twin",
                      "album": "Windowlicker", "progress_ms": 12000, "duration_ms": 367000, "track_id": "4711"}
    assert cover == ("/photo/:/transcode?width=64&height=64&minSize=1&upscale=1"
                     "&url=%2Flibrary%2Fmetadata%2F4710%2Fthumb%2F1700000000")
    assert parse_plex({"MediaContainer": {"size": 0}}) == IDLE


def test_parse_lastfm():
    assert parse_lastfm(LASTFM) == ({"is_playing": True, "title": "Digital Love", "artist": "Daft Punk",
                                     "album": "Discovery", "track_id": "Daft Punk - Digital Love"},
                                    "https://lastfm.freetls.fastly.net/i/u/64s/a.png")
    last_only = {"recenttracks": {"track": LASTFM["recenttracks"]["track"][1]}}  # single track: no list
    assert parse_lastfm(last_only) == IDLE
    with pytest.raises(ValueError, match="User not found"):
        parse_lastfm({"error": 6, "message": "User not found"})


def test_parse_mpd():
    song, status = parse_mpd(MPD_SONG), parse_mpd(MPD_STATUS)
    assert song["Artist"] == "Boards of Canada" and song["Last-Modified"] == "2024-01-01T10:00:00Z"
    assert mpd_values(song, status) == {"is_playing": True, "title": "Roygbiv", "artist": "Boards of Canada",
                                        "album": "Music Has the Right to Children", "progress_ms": 37214,
                                        "duration_ms": 150694, "track_id": "42"}
    assert mpd_values({}, {"state": "stop"}) == IDLE[0]
    stream = mpd_values({"file": "http://radio/stream.mp3", "Name": "Radio X", "Id": "3"}, {"state": "pause"})
    assert stream["title"] == "Radio X" and stream["duration_ms"] == 1 and not stream["is_playing"]


class FakeWriter:
    def __init__(self):
        self.sent = b""

    def write(self, data):
        self.sent += data


def run_mpd(answer: bytes, password: str = ""):
    async def go():
        reader = asyncio.StreamReader()
        reader.feed_data(answer)
        reader.feed_eof()
        writer = FakeWriter()
        return await mpd_query(reader, writer, password), writer.sent
    return asyncio.run(go())


def test_mpd_protocol():
    answer = f"OK MPD 0.23.5\nOK\n{MPD_SONG}OK\n{MPD_STATUS}OK\n".encode()
    (song, status), sent = run_mpd(answer, 'pa"ss')
    assert sent == b'password "pa\\"ss"\ncurrentsong\nstatus\n'
    assert song == MPD_SONG and status == MPD_STATUS
    with pytest.raises(ValueError, match="incorrect password"):
        run_mpd(b"OK MPD 0.23.5\nACK [3@0] {password} incorrect password\n", "x")
    with pytest.raises(ValueError, match="not an MPD"):
        run_mpd(b"SSH-2.0-OpenSSH\n")
    with pytest.raises(ConnectionError):
        run_mpd(b"OK MPD 0.23.5\nfile: a.mp3\n")


def test_parse_sonos():
    values, cover = parse_sonos(position(DIDL), transport("PLAYING"), "192.168.1.40")
    assert values == {"is_playing": True, "title": "Heroes & Villains", "artist": "Metro Boomin",
                      "album": "Heroes & Villains", "progress_ms": 62000, "duration_ms": 245000,
                      "track_id": "x-sonos-spotify:abc#Heroes & Villains"}
    assert cover == "http://192.168.1.40:1400/getaa?s=1&u=x-sonos-spotify%3aabc"
    assert parse_sonos(position(DIDL), transport("PAUSED_PLAYBACK"), "h")[0]["is_playing"] is False
    assert parse_sonos(position(DIDL), transport("STOPPED"), "h") == IDLE
    assert parse_sonos(position("NOT_IMPLEMENTED"), transport("PLAYING"), "h") == IDLE
    assert hms_ms("1:00:01") == 3_601_000 and hms_ms("NOT_IMPLEMENTED") == 0 and hms_ms("") == 0
    evil = '<!DOCTYPE x [<!ENTITY a "aaaa">]><DIDL-Lite><item><dc:title>&a;</dc:title></item></DIDL-Lite>'
    with pytest.raises(ValueError, match="DTD"):
        parse_sonos(position(evil), transport("PLAYING"), "h")


def test_cover_fetched_once_per_track(app, monkeypatch):
    gets, covers = [], []
    png = io.BytesIO()
    Image.new("RGB", (64, 64), "#ff0000").save(png, "PNG")

    async def fake_get_json(url, headers=None, timeout=10):
        return PLEX

    async def fake_get_bytes(url, headers=None, timeout=10, limit=0):
        covers.append((url, headers))
        return png.getvalue()

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(ModAPI, "get_bytes", staticmethod(fake_get_bytes))
    svc = SERVICE_TYPES["plex"](id="media", server_url="http://plex.local:32400/", plex_token="t0k")
    for _ in range(3):
        gets.append(asyncio.run(svc.fetch()))
    assert gets[0]["title"] == "Windowlicker" and len(covers) == 1
    assert covers[0][0].startswith("http://plex.local:32400/photo/:/transcode?")
    assert covers[0][1]["X-Plex-Token"] == "t0k" and "t0k" not in svc.model_dump_json()
    assert app.assets.image("media_cover") is not None
    # for the plain-element template: colors from the red cover, position as running values
    assert gets[2]["tint"].startswith("#5") and gets[2]["accent"] == "#ff0000"
    assert gets[2]["position"]["from"] == 12.0 and gets[2]["position"]["rate"] == 0  # paused
    with pytest.raises(ValueError, match="needed"):
        asyncio.run(SERVICE_TYPES["jellyfin"](id="j").fetch())


@pytest.mark.parametrize(("kind", "field", "bad"), [
    ("jellyfin", "server_url", "file:///etc/passwd"), ("plex", "server_url", "plex.local"),
    ("mpd", "host", "a b"), ("sonos", "host", "1.2.3.4/x?"), ("sonos", "interval", 1),
])
def test_settings_are_validated(app, kind, field, bad):
    with pytest.raises(ValidationError):
        SERVICE_TYPES[kind](id=kind, **{field: bad})


def test_templates_render(app):
    data = {"media.is_playing": True, "media.title": "Roygbiv", "media.artist": "Boards of Canada",
            "media.progress_ms": 37000, "media.duration_ms": 150000, "media.track_id": "42"}
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            scene = app.scenes.parse_dict(app.templates_for(size, lang)["media/now-playing"])
            for f in range(3):
                scene.tick(f / 10, Context(data=data), size)
            assert scene._layer.getbbox()


def test_a_failed_cover_is_tried_again_a_few_times(app, monkeypatch):
    covers = []

    async def fake_get_json(url, headers=None, timeout=10):
        return PLEX

    async def fake_get_bytes(url, headers=None, timeout=10):
        covers.append(url)
        if len(covers) <= failures:
            raise OSError("timeout")
        buf = io.BytesIO()
        Image.new("RGB", (8, 8), "red").save(buf, "PNG")
        return buf.getvalue()

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(ModAPI, "get_bytes", staticmethod(fake_get_bytes))
    for failures, want in ((1, 2), (9, 3)):  # noqa: B007 - read by fake_get_bytes
        covers.clear()
        svc = SERVICE_TYPES["plex"](id="media", server_url="http://plex.local:32400", plex_token="t0k")
        for _ in range(5):
            assert asyncio.run(svc.fetch())["title"]
        assert len(covers) == want  # then it is there, or given up
        assert (app.assets.image("media_cover") is not None) is (want == 2)
