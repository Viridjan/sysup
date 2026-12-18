import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

PanelWindow {
    id: root
    anchors { right: true; top: true }
    margins { right: 28; top: 28 }
    implicitWidth: 384
    implicitHeight: 198 + card.height
    color: "transparent"
    exclusionMode: ExclusionMode.Normal
    WlrLayershell.layer: WlrLayer.Bottom
    WlrLayershell.namespace: "desktop-widgets"
    mask: Region {}

    readonly property string cacheDir: (Quickshell.env("XDG_CACHE_HOME") || Quickshell.env("HOME") + "/.cache") + "/DankMaterialShell/"
    property var theme: ({})
    property var typography: ({})
    readonly property color accent: theme.primary || "#d0bcff"
    readonly property color muted: theme.on_surface_variant || "#cac4cf"
    readonly property color track: theme.outline_variant || "#49454e"
    readonly property var families: Qt.fontFamilies()
    readonly property bool hasIcons: families.includes("MesloLGS Nerd Font")

    FileView {
        watchChanges: true
        onFileChanged: reload()
        path: root.cacheDir + "dms-colors.json"
        onLoaded: {
            const data = JSON.parse(text())
            root.theme = data.colors[data.mode] || {}
            console.info("Widget theme:", data.mode, root.theme.primary)
        }
    }
    FileView {
        watchChanges: true
        onFileChanged: reload()
        path: root.cacheDir + "dms-typography.json"
        onLoaded: root.typography = JSON.parse(text())
    }

    SystemClock { id: clock; precision: SystemClock.Seconds }
    component Label: Text {
        color: root.theme.on_surface || "#e6e0e9"
        font.family: root.families.includes(root.typography.fontFamily) ? root.typography.fontFamily : "Adwaita Sans"
        font.pixelSize: 20
        horizontalAlignment: Text.AlignHCenter
    }
    component Tile: Rectangle {
        width: 186; height: 186
        radius: 12
        color: root.theme.surface_container || "#211f24"
        border.width: 1
        border.color: Qt.alpha(root.accent, 0.3)
    }
    Tile {
        radius: 93
        Canvas {
            anchors.fill: parent
            property color accent: root.accent
            property color track: root.track
            onAccentChanged: requestPaint()
            onTrackChanged: requestPaint()
            property int seconds: clock.date.getSeconds()
            onSecondsChanged: requestPaint()
            onPaint: {
                const c = getContext("2d")
                c.reset()
                c.lineWidth = 6
                c.lineCap = "round"
                for (const progress of [60, seconds]) {
                    c.beginPath()
                    c.strokeStyle = progress === 60 ? track.toString() : accent.toString()
                    c.arc(93, 93, 71, -Math.PI/2, Math.PI*(progress/30-0.5))
                    c.stroke()
                }
            }
        }
        Label {
            anchors.centerIn: parent
            font.family: root.families.includes(root.typography.monoFontFamily) ? root.typography.monoFontFamily : "Adwaita Mono"
            font.pixelSize: 35
            text: Qt.formatTime(clock.date, "HH\nmm")
        }
    }
    Tile {
        anchors.right: parent.right
        Column {
            anchors.centerIn: parent
            spacing: 12
            Label { anchors.horizontalCenter: parent.horizontalCenter; text: Qt.formatDate(clock.date, "MMMM") }
            Label { anchors.horizontalCenter: parent.horizontalCenter; color: root.accent; text: clock.date.getDate(); font.pixelSize: 36 }
            Label { anchors.horizontalCenter: parent.horizontalCenter; text: Qt.formatDate(clock.date, "dddd"); color: root.muted }
        }
    }

    property var forecast: null
    property string status: "Loading forecast…"
    property string coordinates: ""
    FileView {
        id: session
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/DankMaterialShell/session.json"
        watchChanges: true
        onFileChanged: reload()
        onLoaded: {
            const coords = JSON.parse(text()).weatherCoordinates || ""
            if (coords !== root.coordinates || !coords) {
                root.coordinates = coords
                root.forecast = null
                root.refresh()
            }
        }
        onLoadFailed: root.status = "Set a weather location in Dux"
    }
    function refresh() {
        const parts = coordinates.split(",").map(Number)
        if (parts.length !== 2 || !parts.every(Number.isFinite)) {
            status = "Set a weather location in Dux"
            return
        }
        if (weather.running) return
        weather.command = ["curl", "-fsS", "--max-time", "20",
            "https://api.open-meteo.com/v1/forecast?latitude=" + parts[0] + "&longitude=" + parts[1]
            + "&current=temperature_2m,weather_code,is_day,apparent_temperature,relative_humidity_2m,wind_speed_10m,wind_gusts_10m,pressure_msl,cloud_cover,visibility,wind_direction_10m,dew_point_2m,uv_index"
            + "&hourly=temperature_2m,weather_code,is_day,precipitation_probability"
            + "&daily=temperature_2m_max,temperature_2m_min,sunrise,sunset,weather_code,precipitation_probability_max,daylight_duration&timezone=auto&forecast_days=6"]
        weather.running = true
    }
    Process {
        id: weather
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const data = JSON.parse(text)
                    data.start = data.hourly.time.indexOf(data.current.time.slice(0,13) + ":00")
                    if (data.start < 0 || !data.daily) throw Error()
                    root.forecast = data
                    root.status = ""
                    console.info("Weather updated:", data.daily.time.length - 1, "future days, UV / dew point / wind direction / daylight:", data.current.uv_index, data.current.dew_point_2m, data.current.wind_direction_10m, data.daily.daylight_duration[0])
                } catch (e) {
                    root.status = root.forecast ? "Last known forecast" : "Weather unavailable"
                }
            }
        }
    }
    Timer { interval: 900000; repeat: true; running: true; onTriggered: root.refresh() }
    function icon(code, day) {
        if (code === 0) return day ? (hasIcons ? "\ue30d" : "☀️") : (hasIcons ? "\ue32b" : "🌙")
        if (code <= 2 && day) return (hasIcons ? "\ue302" : "🌤️")
        if (code <= 3) return (hasIcons ? "\ue312" : "☁️")
        if (code <= 48) return (hasIcons ? "\ue313" : "🌫️")
        if (code >= 95) return (hasIcons ? "\ue31d" : "⛈️")
        if ((code >= 71 && code <= 77) || code >= 85) return (hasIcons ? "\ue31a" : "🌨️")
        return (hasIcons ? "\ue318" : "🌧️")
    }
    Tile {
        anchors.bottom: parent.bottom
        width: parent.width
        property var f: root.forecast
        id: card
        // Reserve space for the desktop bar, margins and clock row on smaller screens.
        readonly property int days: Math.max(0, Math.min(5, Math.floor((root.screen.height - 733) / 34)))
        height: f ? 415 + days * 34 : 186
        function compass(degrees) {
            if (!Number.isFinite(degrees)) return "—"
            return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(degrees / 45) % 8]
        }
        function duration(seconds) {
            if (!Number.isFinite(seconds)) return "—"
            const minutes = Math.round(seconds / 60)
            return Math.floor(minutes / 60) + "h " + minutes % 60 + "m"
        }
        function value(number, unit) {
            return Number.isFinite(number) ? Math.round(number) + unit : "—"
        }
        Label { color: root.accent; font.family: root.hasIcons ? "MesloLGS Nerd Font" : "Noto Color Emoji";
            x: 14; y: 12; width: 46; font.pixelSize: 32
            text: card.f ? root.icon(card.f.current.weather_code, card.f.current.is_day) : ""
        }
        Label {
            x: 68; y: 17; font.pixelSize: 26
            text: card.f ? Math.round(card.f.current.temperature_2m) + "°C" : ""
        }
        Label {
            anchors.right: parent.right; anchors.rightMargin: 22; y: 14
            font.pixelSize: 15
            text: card.f ? Math.round(card.f.daily.temperature_2m_max[0]) + "° ↑\n" + Math.round(card.f.daily.temperature_2m_min[0]) + "° ↓" : ""
        }
        Label {
            x: 156; y: 24; width: 140
            font.pixelSize: 15; color: root.muted
            text: card.f ? "Feels like " + card.value(card.f.current.apparent_temperature, "°C") : ""
        }
        Grid {
            columns: 4; rowSpacing: 10
            visible: !!card.f
            x: 12; y: 67
            Repeater {
                model: card.f ? [
                    ["Humidity", card.value(card.f.current.relative_humidity_2m, "%")],
                    ["Wind", card.value(card.f.current.wind_speed_10m, " km/h")],
                    ["Sunrise", card.f.daily.sunrise[0]?.slice(-5) ?? "—"],
                    ["Sunset", card.f.daily.sunset[0]?.slice(-5) ?? "—"],
                    ["Cloud cover", card.value(card.f.current.cloud_cover, "%")],
                    ["Gusts", card.value(card.f.current.wind_gusts_10m, " km/h")],
                    ["Visibility", Number.isFinite(card.f.current.visibility) ? (card.f.current.visibility / 1000).toFixed(1) + " km" : "—"],
                    ["Pressure", card.value(card.f.current.pressure_msl, " hPa")],
                    ["UV index", Number.isFinite(card.f.current.uv_index) ? card.f.current.uv_index.toFixed(1) : "—"],
                    ["Wind from", card.compass(card.f.current.wind_direction_10m)],
                    ["Dew point", card.value(card.f.current.dew_point_2m, "°C")],
                    ["Daylight", card.duration(card.f.daily.daylight_duration[0])]
                ] : []
                delegate: Column {
                    required property var modelData
                    spacing: 3
                    Label { width: 90; font.pixelSize: 13; color: root.muted; text: parent.modelData[0] }
                    Label { width: 90; font.pixelSize: 15; text: parent.modelData[1] }
                }
            }
        }
        Rectangle { visible: !!card.f; x: 20; y: 222; width: parent.width - 40; height: 1; color: root.track }
        Row {
            y: 236; anchors.horizontalCenter: parent.horizontalCenter
            Repeater {
                model: card.f ? 5 : 0
                Column {
                    required property int index
                    property int i: card.f ? card.f.start + index : 0
                    property var h: card.f?.hourly
                    width: 72; spacing: 4
                    Label { width: 72; color: root.muted; font.pixelSize: 14; text: parent.h?.time[parent.i].slice(-5) ?? "" }
                    Label { color: root.accent; font.family: root.hasIcons ? "MesloLGS Nerd Font" : "Noto Color Emoji"; width: 72; font.pixelSize: 23; text: parent.h ? root.icon(parent.h.weather_code[parent.i], parent.h.is_day[parent.i]) : "" }
                    Label { width: 72; font.pixelSize: 16; text: parent.h ? Math.round(parent.h.temperature_2m[parent.i]) + "°" : "" }
                    Label {
                        width: 72; font.pixelSize: 14; color: root.accent
                        text: card.value(parent.h?.precipitation_probability[parent.i], "%")
                    }
                }
            }
        }
        Label {
            width: parent.width; y: 346; visible: !!card.f
            font.pixelSize: 12; color: root.accent
            text: "Chance of precipitation"
        }
        Rectangle { visible: !!card.f; x: 20; y: 371; width: parent.width - 40; height: 1; color: root.track }
        Column {
            x: 20; y: 380
            Repeater {
                model: card.f ? card.days : 0
                delegate: Item {
                    required property int index
                    readonly property int day: index + 1
                    readonly property var daily: card.f?.daily
                    width: 344; height: 34
                    Label {
                        anchors.verticalCenter: parent.verticalCenter
                        font.pixelSize: 15
                        text: parent.daily ? Qt.formatDate(new Date(parent.daily.time[parent.day] + "T12:00:00"), "ddd d") : ""
                    }
                    Label {
                        x: 85; width: 40; anchors.verticalCenter: parent.verticalCenter
                        color: root.accent; font.pixelSize: 21
                        font.family: root.hasIcons ? "MesloLGS Nerd Font" : "Noto Color Emoji"
                        text: parent.daily ? root.icon(parent.daily.weather_code[parent.day], true) : ""
                    }
                    Label {
                        x: 141; width: 58; anchors.verticalCenter: parent.verticalCenter
                        font.pixelSize: 14; color: root.accent
                        text: card.value(parent.daily?.precipitation_probability_max[parent.day], "%")
                    }
                    Label {
                        anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                        font.pixelSize: 15
                        text: card.value(parent.daily?.temperature_2m_max[parent.day], "° ↑") + "    "
                            + card.value(parent.daily?.temperature_2m_min[parent.day], "° ↓")
                    }
                }
            }
        }
        Label {
            width: parent.width; y: card.f ? card.height - 27 : 78; font.pixelSize: card.f ? 12 : 16
            color: root.muted; text: root.status || (card.f ? "Open-Meteo  ·  " + card.f.current.time.slice(-5) : "")
        }
    }
}
