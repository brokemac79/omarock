import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui as Ui

Ui.BarWidget {
    id: root
    moduleName: "io.github.brokemac79.omarock"
    property var report: ({})
    property double clock: Date.now()
    property string lastError: ""
    readonly property string base: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME")+"/.config")+"/omarchy/plugins/io.github.brokemac79.omarock"
    readonly property string python: (Quickshell.env("XDG_DATA_HOME") || Quickshell.env("HOME")+"/.local/share")+"/omarock/venv/bin/python"
    readonly property bool stale: !report.at || clock-Date.parse(report.at)>180000
    readonly property bool opened: panel.opened
    readonly property bool popoutSwitchClosing: panel.popoutSwitchClosing
    implicitWidth: button.implicitWidth
    implicitHeight: button.implicitHeight
    property string phase: "checking"
    readonly property bool ready: phase === "ready"
    function prepare(install) {
        if (runtimeCheck.running || ready) return
        phase = install ? "installing" : "checking"
        runtimeCheck.command = ["/usr/bin/python3", "-I", base + "/runtime.py", install ? "install" : "check"]
        runtimeCheck.running = true
    }
    Component.onCompleted: prepare(false)
    Process {
        id: runtimeCheck
        stdout: StdioCollector {
            onStreamFinished: {
                try { root.phase = JSON.parse(text).state || "failed" }
                catch (e) { root.phase = "failed" }
            }
        }
        onExited: function(code) { if (code !== 0) root.phase = "failed" }
    }
    function open() { panel.open(); refresh() }
    function close() { panel.close() }
    function toggle() { opened ? close() : open() }
    function closeForPopoutSwitch() { panel.closeForPopoutSwitch() }
    function refresh() { if(!ready || panel.authActive || panel.importing)return; if(!fetcher.running && report.authPresent) fetcher.running=true; else if(!reader.running) reader.running=true }
    Process {
        id: reader
        command: ["/usr/bin/python3",root.base+"/omarock.py","cached"]
        stdout: StdioCollector { onStreamFinished: { try { var r=JSON.parse(text); if(!r.error){root.report=r;if(r.authPresent && root.opened && !panel.authActive && !fetcher.running)fetcher.running=true}else root.lastError=r.error } catch(e) { root.lastError="Cannot read cached status" } } }
    }
    Process {
        id: fetcher
        command: [root.python,root.base+"/omarock.py","snapshot"]
        stdout: StdioCollector { onStreamFinished: { try { var r=JSON.parse(text); if(r.error)root.lastError=r.error;else {r.authPresent=true;root.report=r;root.lastError=""} } catch(e) { root.lastError="Refresh failed" } } }
    }
    Timer { interval: root.opened ? 60000 : 120000; running: root.ready; repeat: true; triggeredOnStart: true; onTriggered: {root.clock=Date.now();root.refresh()} }
    Ui.WidgetButton {
        id: button
        anchors.fill: parent
        bar: root.bar
        text: !root.ready ? "󰤄 Setup" : "󰤄 "+(root.stale ? "—" : root.report.battery+"%")
        tooltipText: !root.ready ? "Open OmaRock setup" : "OmaRock · "+(root.stale ? "Cached / stale" : root.report.state)+" · click to open OmaRock app"
        onPressed: function(b) { if(b===Qt.MiddleButton)root.refresh();else root.open() }
    }
    RockPanel {
        id: panel
        bar: root.bar
        settings: root.settings
        anchorItem: button
        hostWidget: root
        report: root.report
        stale: root.stale
        fetching: fetcher.running
        lastError: root.lastError
        python: root.ready ? root.python : ""
        base: root.base
        onRefreshRequested: root.refresh()
        onMapsImported: function(value) {value.authPresent=true;root.report=value;root.lastError=""}
        onSignedIn: {root.report=Object.assign({},root.report,{authPresent:true});root.lastError="";root.refresh()}
    }
}
