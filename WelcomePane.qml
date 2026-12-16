import QtQuick
import qs.Commons
import qs.Commons as Commons

Item {
    id: pane
    property string phase: "checking"
    readonly property bool busy: phase === "checking" || phase === "installing"
    signal installRequested()
    signal checkRequested()
    signal dismissed()

    Column {
        anchors.centerIn: parent
        width: Math.min(490, parent.width - 56)
        spacing: 18
        Text {
            text: "OMAROCK    /    SETUP"
            color: Commons.Color.accent
            font.family: Style.font.family
            font.pixelSize: 12
            font.letterSpacing: 2
        }
        Text {
            width: parent.width
            text: pane.phase === "installing" ? "Preparing your workspace…" : "Welcome to OmaRock"
            color: Commons.Color.foreground
            font.family: Style.font.family
            font.pixelSize: 26
            font.bold: true
            wrapMode: Text.WordWrap
        }
        Text {
            width: parent.width
            color: Commons.Color.foreground
            font.family: Style.font.family
            font.pixelSize: 15
            lineHeight: 1.35
            wrapMode: Text.WordWrap
            text: {
                switch (pane.phase) {
                case "checking": return "Checking the local Python environment…"
                case "available": return "To show your maps and robot status, OmaRock needs a private Python environment. With your permission, uv will download Python 3.12 if needed and install python-roborock 7.23.2 and its dependencies under your user account."
                case "installing": return "Downloading and verifying the components. This can take a few minutes. You can close this window while setup finishes."
                case "missing": return "OmaRock needs uv. Install the uv package using Omarchy’s package manager, then check again."
                case "incompatible": return "Your existing Python environment could not load the required libraries. It has not been replaced. See Recovery in the README before trying again."
                default: return "Setup couldn’t finish. Check your internet connection, available disk space and Python installation, then check again."
                }
            }
        }
        Rectangle { width: parent.width; height: 1; color: Commons.Color.foreground; opacity: 0.16 }
        Text {
            width: parent.width
            text: "Next: sign in with an email code or continue with your existing session. Setup never enables robot controls or scheduled cleaning."
            wrapMode: Text.WordWrap
            color: Commons.Color.foreground
            opacity: 0.78
            font.family: Style.font.family
            font.pixelSize: 13
            lineHeight: 1.25
        }
        Flow {
            width: parent.width
            spacing: 12
            RockButton {
                visible: !pane.busy
                primary: true
                text: pane.phase === "available" ? "Install components" : "Check again"
                onClicked: {
                    if (pane.phase === "available") pane.installRequested()
                    else pane.checkRequested()
                }
            }
            RockButton {
                text: pane.phase === "available" ? "Not now" : "Close"
                onClicked: pane.dismissed()
            }
        }
    }
}
