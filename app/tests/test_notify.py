from notify import NotificationWatcher, _badge_count, _name_from_id, _norm


def test_norm():
    assert _norm("Spotify Music") == _norm("spotify-music") == "spotifymusic"


def test_name_from_app_id():
    assert _name_from_id("com.squirrel.Discord.Discord") == "Discord"
    assert _name_from_id("Microsoft.Office.Desktop!Excel") == "Excel"
    assert _name_from_id("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify") == "Spotify"


def test_badge_count():
    assert [_badge_count(b) for b in ("", "3", "•", "120")] == [0, 3, 1, 99]


def test_mac_badges_become_matchable_notes():
    w = NotificationWatcher()
    w._update_mac("Discord\t2\nSafari\t\nSlack\t•\n")
    assert len(w.matching("discord")) == 2
    assert len(w.matching("Slack, Teams")) == 1
    assert w.matching("Safari") == [] and w.matching("") == []
    assert {"Discord", "Safari", "Slack"} <= set(w.app_names())
