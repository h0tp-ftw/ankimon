"""Browser destinations shared by the desktop menu and dialogs."""

ISSUES_URL = "https://github.com/h0tp-ftw/ankimon/issues"
BUG_REPORT_URL = f"{ISSUES_URL}/new?template=bug_report.md"


def _open_url(url: str) -> None:
    from PyQt6.QtCore import QUrl
    from PyQt6.QtGui import QDesktopServices

    QDesktopServices.openUrl(QUrl(url))


def open_browser_window():
    _open_url("https://pokepast.es/")


def open_team_builder():
    _open_url("https://play.pokemonshowdown.com/teambuilder")


def rate_addon_url():
    _open_url("https://ankiweb.net/shared/review/1908235722")


def report_bug():
    _open_url(BUG_REPORT_URL)


def browse_issues():
    _open_url(ISSUES_URL)


def join_discord_url():
    _open_url("https://discord.gg/hcq53X5mcu")


def open_leaderboard_url():
    _open_url("https://leaderboard.ankimon.com/leaderboard")
