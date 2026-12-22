import QtQuick
import QtQuick.Layouts
import QtQuick.Effects
import qs.Common
import qs.Services
import qs.Modules.Plugins
import qs.DCommon.Widgets

DesktopPluginComponent {
    id: root

    minWidth: {
        switch (viewMode) {
        case "compact":
            return 80;
        case "standard":
            return 140;
        case "detailed":
            return 200;
        case "forecast":
            return 280;
        default:
            return 160;
        }
    }
    minHeight: {
        switch (viewMode) {
        case "compact":
            return 80;
        case "standard":
            return 100;
        case "detailed":
            return 200;
        case "forecast":
            return 320;
        default:
            return 140;
        }
    }

    property string viewMode: pluginData.viewMode ?? "standard"
    property real backgroundOpacity: (pluginData.backgroundOpacity ?? 80) / 100
    property string colorMode: pluginData.colorMode ?? "primary"
    property color customColor: pluginData.customColor ?? "#ffffff"
    property bool showLocation: pluginData.showLocation ?? true
    property bool showCondition: pluginData.showCondition ?? true
    property bool showFeelsLike: pluginData.showFeelsLike ?? true
    property bool showHumidity: pluginData.showHumidity ?? true
    property bool showWind: pluginData.showWind ?? true
    property bool showPressure: pluginData.showPressure ?? false
    property bool showPrecipitation: pluginData.showPrecipitation ?? true
    property bool showSunTimes: pluginData.showSunTimes ?? true
    property bool showForecast: pluginData.showForecast ?? true
    property int forecastDays: pluginData.forecastDays ?? 5
    property bool showHourlyForecast: pluginData.showHourlyForecast ?? false
    property int hourlyCount: pluginData.hourlyCount ?? 6

    readonly property color accentColor: {
        switch (colorMode) {
        case "secondary":
            return "#88C0D0";
        case "custom":
            return customColor;
        default:
            return "#88C0D0";
        }
    }

    readonly property color bgColor: Theme.withAlpha("#2E3440", backgroundOpacity)
    readonly property color tileBg: Theme.withAlpha("#3B4252", backgroundOpacity)
    readonly property color textColor: "#D8DEE9"
    readonly property color dimColor: "#81A1C1"

    readonly property bool available: WeatherService.weather.available
    readonly property var weather: WeatherService.weather

    readonly property real scaleFactor: Math.min(width, height) / 200
    readonly property int scaledMargin: {
        switch (viewMode) {
        case "compact":
            return 0;
        case "standard":
            return 2;
        default:
            return Math.round(Math.max(4, Theme.spacingS * scaleFactor));
        }
    }
    readonly property int scaledSpacing: Math.round(Math.max(1, Theme.spacingXS * scaleFactor))

    Ref {
        service: WeatherService
    }

    Rectangle {
        anchors.fill: parent
        radius: Theme.cornerRadius
        color: root.bgColor
        border.width: 0

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: root.scaledMargin
            spacing: root.scaledSpacing

            Loader {
                id: headerLoader
                Layout.fillWidth: true
                Layout.fillHeight: {
                    switch (root.viewMode) {
                    case "compact":
                    case "standard":
                        return true;
                    case "detailed":
                        return !root.showForecast;
                    case "forecast":
                        return false;
                    default:
                        return true;
                    }
                }
                Layout.preferredHeight: {
                    if (root.viewMode === "forecast")
                        return 50;
                    if (root.viewMode === "detailed" && root.showForecast)
                        return 70;
                    return -1;
                }
                sourceComponent: {
                    switch (root.viewMode) {
                    case "compact":
                        return compactView;
                    case "standard":
                        return standardView;
                    case "detailed":
                        return detailedView;
                    case "forecast":
                        return forecastHeaderView;
                    default:
                        return standardView;
                    }
                }
            }

            Loader {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: root.viewMode === "forecast" || (root.viewMode === "detailed" && root.showForecast)
                active: visible
                sourceComponent: forecastSection
            }
        }

        Column {
            anchors.centerIn: parent
            spacing: Theme.spacingS
            visible: !root.available

            DIcon {
                name: "cloud_off"
                size: Theme.iconSize * 1.5
                color: root.dimColor
                anchors.horizontalCenter: parent.horizontalCenter
            }

            StyledText {
                text: I18n.trFor("dankDesktopWeather", "No Weather Data")
                font.pixelSize: Theme.fontSizeSmall
                color: root.dimColor
                anchors.horizontalCenter: parent.horizontalCenter
            }
        }
    }

    Component {
        id: compactView

        Item {
            id: compactRoot
            visible: root.available

            readonly property int baseSize: Math.min(width, height)
            readonly property int iconSize: Math.round(baseSize * 0.55)
            readonly property int tempFontSize: Math.round(baseSize * 0.22)

            Column {
                anchors.centerIn: parent
                spacing: 0

                DIcon {
                    name: WeatherService.getWeatherIcon(root.weather.wCode)
                    size: compactRoot.iconSize
                    color: root.accentColor
                    anchors.horizontalCenter: parent.horizontalCenter

                    layer.enabled: true
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowHorizontalOffset: 0
                        shadowVerticalOffset: 2
                        shadowBlur: 0.6
                        shadowColor: Theme.shadowMedium
                        shadowOpacity: 0.2
                    }
                }

                StyledText {
                    text: WeatherService.formatTemp(root.weather.temp, true, false)
                    font.pixelSize: compactRoot.tempFontSize
                    font.weight: Font.Light
                    color: root.textColor
                    anchors.horizontalCenter: parent.horizontalCenter
                }
            }
        }
    }

    Component {
        id: standardView

        Item {
            id: standardRoot
            visible: root.available

            readonly property int baseSize: Math.min(width, height)
            readonly property int iconSize: Math.round(baseSize * 0.55)
            readonly property int tempFontSize: Math.round(baseSize * 0.28)
            readonly property int labelFontSize: Math.max(9, Math.round(baseSize * 0.12))

            RowLayout {
                anchors.centerIn: parent
                width: parent.width
                spacing: Math.round(baseSize * 0.04)

                DIcon {
                    name: WeatherService.getWeatherIcon(root.weather.wCode)
                    size: standardRoot.iconSize
                    color: root.accentColor

                    layer.enabled: true
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowHorizontalOffset: 0
                        shadowVerticalOffset: 3
                        shadowBlur: 0.7
                        shadowColor: Theme.shadowMedium
                        shadowOpacity: 0.2
                    }
                }

                Column {
                    Layout.fillWidth: true
                    spacing: 0

                    StyledText {
                        text: WeatherService.formatTemp(root.weather.temp, true, false)
                        font.pixelSize: standardRoot.tempFontSize
                        font.weight: Font.Light
                        color: root.textColor
                    }

                    StyledText {
                        visible: root.showCondition
                        text: WeatherService.getWeatherCondition(root.weather.wCode)
                        font.pixelSize: standardRoot.labelFontSize
                        color: root.dimColor
                        elide: Text.ElideRight
                        width: parent.width
                    }

                    StyledText {
                        visible: root.showLocation && root.weather.city
                        text: root.weather.city
                        font.pixelSize: standardRoot.labelFontSize
                        color: root.dimColor
                        elide: Text.ElideRight
                        width: parent.width
                    }
                }
            }
        }
    }

    Component {
        id: detailedView

        Item {
            id: detailedRoot
            visible: root.available

            readonly property int baseSize: 170
            readonly property int iconSize: Math.round(Math.max(28, Math.min(56, baseSize * 0.28)))
            readonly property int tempFontSize: Math.round(Math.max(16, Math.min(32, baseSize * 0.16)))
            readonly property int labelFontSize: 13   // the forecast's itemFontSize: one size for all small text (2026-12-22, user)
            readonly property int smallIconSize: Math.round(Math.max(12, Math.min(16, baseSize * 0.07)))
            readonly property int itemSpacing: Math.round(Math.max(2, Math.min(8, baseSize * 0.04)))

            ColumnLayout {
                anchors.fill: parent
                spacing: detailedRoot.itemSpacing

                RowLayout {
                    Layout.fillWidth: true
                    spacing: detailedRoot.itemSpacing * 2

                    DIcon {
                        name: WeatherService.getWeatherIcon(root.weather.wCode)
                        size: detailedRoot.iconSize
                        color: root.accentColor

                        layer.enabled: true
                        layer.effect: MultiEffect {
                            shadowEnabled: true
                            shadowHorizontalOffset: 0
                            shadowVerticalOffset: 3
                            shadowBlur: 0.7
                            shadowColor: Theme.shadowMedium
                            shadowOpacity: 0.2
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0

                        StyledText {
                            text: WeatherService.formatTemp(root.weather.temp, true, false)
                            font.pixelSize: detailedRoot.tempFontSize
                            font.weight: Font.Light
                            color: root.textColor
                        }

                        StyledText {
                            visible: root.showCondition
                            text: WeatherService.getWeatherCondition(root.weather.wCode)
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                            font.pixelSize: detailedRoot.labelFontSize
                            color: root.dimColor
                        }

                        StyledText {
                            visible: root.showLocation && root.weather.city
                            text: root.weather.city
                            font.pixelSize: detailedRoot.labelFontSize
                            color: root.dimColor
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }

                    Item {
                        Layout.fillWidth: true
                    }

                    RowLayout {
                        spacing: detailedRoot.itemSpacing * 2

                        WeatherMetric {
                            visible: root.showFeelsLike
                            icon: "device_thermostat"
                            label: I18n.trFor("dankDesktopWeather", "Feels")
                            value: WeatherService.formatTemp(root.weather.feelsLike, true, true)
                            accentColor: root.accentColor
                            textColor: root.textColor
                            dimColor: root.dimColor
                            iconSize: detailedRoot.smallIconSize
                            fontSize: detailedRoot.labelFontSize
                        }

                        WeatherMetric {
                            visible: root.showHumidity
                            icon: "humidity_percentage"
                            label: I18n.trFor("dankDesktopWeather", "Humidity")
                            value: WeatherService.formatPercent(root.weather.humidity)
                            accentColor: root.accentColor
                            textColor: root.textColor
                            dimColor: root.dimColor
                            iconSize: detailedRoot.smallIconSize
                            fontSize: detailedRoot.labelFontSize
                        }

                        WeatherMetric {
                            visible: root.showWind
                            icon: "air"
                            label: I18n.trFor("dankDesktopWeather", "Wind")
                            value: {
                                SettingsData.windSpeedUnit;
                                SettingsData.useFahrenheit;
                                return WeatherService.formatSpeed(root.weather.wind) || "--";
                            }
                            accentColor: root.accentColor
                            textColor: root.textColor
                            dimColor: root.dimColor
                            iconSize: detailedRoot.smallIconSize
                            fontSize: detailedRoot.labelFontSize
                        }

                        WeatherMetric {
                            visible: root.showPrecipitation
                            icon: "rainy"
                            label: I18n.trFor("dankDesktopWeather", "Precip")
                            value: WeatherService.formatPercent(root.weather.precipitationProbability)
                            accentColor: root.accentColor
                            textColor: root.textColor
                            dimColor: root.dimColor
                            iconSize: detailedRoot.smallIconSize
                            fontSize: detailedRoot.labelFontSize
                        }

                        WeatherMetric {
                            visible: root.showPressure
                            icon: "speed"
                            label: I18n.trFor("dankDesktopWeather", "Pressure")
                            value: WeatherService.formatPressure(root.weather.pressure)
                            accentColor: root.accentColor
                            textColor: root.textColor
                            dimColor: root.dimColor
                            iconSize: detailedRoot.smallIconSize
                            fontSize: detailedRoot.labelFontSize
                        }
                    }

                    ColumnLayout {
                        visible: root.showSunTimes
                        spacing: 1
                        Layout.alignment: Qt.AlignRight

                        RowLayout {
                            spacing: 2
                            DIcon {
                                name: "wb_twilight"
                                size: detailedRoot.smallIconSize
                                color: root.dimColor
                            }
                            StyledText {
                                text: root.weather.sunrise || "--"
                                font.pixelSize: detailedRoot.labelFontSize
                                color: root.dimColor
                            }
                        }

                        RowLayout {
                            spacing: 2
                            DIcon {
                                name: "bedtime"
                                size: detailedRoot.smallIconSize
                                color: root.dimColor
                            }
                            StyledText {
                                text: root.weather.sunset || "--"
                                font.pixelSize: detailedRoot.labelFontSize
                                color: root.dimColor
                            }
                        }
                    }
                }

                Item {
                    Layout.fillHeight: true
                    visible: !root.showForecast
                }
            }
        }
    }

    Component {
        id: forecastHeaderView

        Item {
            id: forecastHeaderRoot
            visible: root.available

            readonly property int baseSize: Math.min(width, height)
            readonly property int iconSize: Math.round(Math.max(20, baseSize * 0.7))
            readonly property int tempFontSize: Math.round(Math.max(12, baseSize * 0.4))
            readonly property int labelFontSize: Math.round(Math.max(9, baseSize * 0.22))

            RowLayout {
                anchors.fill: parent
                spacing: Math.round(baseSize * 0.15)

                DIcon {
                    name: WeatherService.getWeatherIcon(root.weather.wCode)
                    size: forecastHeaderRoot.iconSize
                    color: root.accentColor

                    layer.enabled: true
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowHorizontalOffset: 0
                        shadowVerticalOffset: 2
                        shadowBlur: 0.6
                        shadowColor: Theme.shadowMedium
                        shadowOpacity: 0.2
                    }
                }

                ColumnLayout {
                    spacing: 0

                    StyledText {
                        text: WeatherService.formatTemp(root.weather.temp, true, false)
                        font.pixelSize: forecastHeaderRoot.tempFontSize
                        font.weight: Font.Light
                        color: root.textColor
                    }

                    StyledText {
                        visible: root.showLocation && root.weather.city
                        text: root.weather.city
                        font.pixelSize: forecastHeaderRoot.labelFontSize
                        color: root.dimColor
                    }
                }

                Item {
                    Layout.fillWidth: true
                }

                GridLayout {
                    columns: 2
                    rowSpacing: 1
                    columnSpacing: Math.round(forecastHeaderRoot.baseSize * 0.1)
                    visible: root.width > 300

                    WeatherMetric {
                        visible: root.showHumidity
                        icon: "humidity_percentage"
                        value: WeatherService.formatPercent(root.weather.humidity)
                        accentColor: root.accentColor
                        textColor: root.textColor
                        dimColor: root.dimColor
                        compact: true
                        iconSize: forecastHeaderRoot.labelFontSize
                        fontSize: forecastHeaderRoot.labelFontSize
                    }

                    WeatherMetric {
                        visible: root.showWind
                        icon: "air"
                        value: {
                            SettingsData.windSpeedUnit;
                            SettingsData.useFahrenheit;
                            return WeatherService.formatSpeed(root.weather.wind) || "--";
                        }
                        accentColor: root.accentColor
                        textColor: root.textColor
                        dimColor: root.dimColor
                        compact: true
                        iconSize: forecastHeaderRoot.labelFontSize
                        fontSize: forecastHeaderRoot.labelFontSize
                    }
                }
            }
        }
    }

    Component {
        id: forecastSection

        ColumnLayout {
            id: forecastRoot
            spacing: root.scaledSpacing
            visible: root.available && root.showForecast

            readonly property int itemFontSize: 13
            readonly property int itemIconSize: 22

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: Theme.withAlpha("#D8DEE9", 0.15)
                visible: root.viewMode === "forecast"
            }

            DListView {
                id: hourlyList
                Layout.fillWidth: true
                Layout.preferredHeight: root.showHourlyForecast ? 86 : 0
                visible: root.showHourlyForecast && root.weather.hourlyForecast?.length > 0
                orientation: ListView.Horizontal
                flickableDirection: Flickable.HorizontalFlick
                spacing: root.scaledSpacing
                clip: true

                readonly property int firstHour: Math.max(0, root.weather.currentHourIndex ?? new Date().getHours())

                model: Math.max(0, Math.min(root.hourlyCount, (root.weather.hourlyForecast?.length ?? 0) - hourlyList.firstHour))

                delegate: Rectangle {
                    required property int index
                    width: (hourlyList.width - (hourlyList.count - 1) * hourlyList.spacing) / Math.max(1, hourlyList.count)
                    height: hourlyList.height
                    radius: Theme.cornerRadius - 2
                    color: root.tileBg

                    property var forecast: root.weather.hourlyForecast?.[hourlyList.firstHour + index] ?? {}

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 2
                        spacing: 0

                        Item {
                            Layout.fillHeight: true
                        }

                        StyledText {
                            text: forecast.time || "--"
                            font.pixelSize: forecastRoot.itemFontSize
                            color: root.dimColor
                            Layout.alignment: Qt.AlignHCenter
                        }

                        RowLayout {
                            spacing: 4
                            Layout.alignment: Qt.AlignHCenter

                            DIcon {
                                name: WeatherService.getWeatherIcon(forecast.wCode, forecast.isDay)
                                size: forecastRoot.itemIconSize
                                color: root.accentColor
                            }

                            StyledText {
                                text: WeatherService.formatTemp(forecast.temp, false)
                                font.pixelSize: forecastRoot.itemFontSize
                                font.weight: Font.Medium
                                color: root.textColor
                            }
                        }

                        Repeater {
                            model: [
                                ["air", WeatherService.formatSpeed(forecast.wind)],
                                ["rainy", WeatherService.formatPercent(forecast.precipitationProbability)]
                            ]

                            RowLayout {
                                required property var modelData
                                spacing: 3
                                Layout.alignment: Qt.AlignHCenter

                                DIcon {
                                    name: modelData[0]
                                    size: 13
                                    color: root.accentColor
                                }

                                StyledText {
                                    text: modelData[1] ?? "--"
                                    font.pixelSize: forecastRoot.itemFontSize
                                    color: root.textColor
                                }
                            }
                        }

                        Item {
                            Layout.fillHeight: true
                        }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: Theme.withAlpha("#D8DEE9", 0.1)
                visible: root.showHourlyForecast && root.weather.hourlyForecast?.length > 0
            }

            DListView {
                id: dailyList
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: root.scaledSpacing
                clip: true

                readonly property int itemCount: Math.max(0, Math.min(root.forecastDays, (root.weather.forecast?.length ?? 0) - 1))
                readonly property int dynamicItemHeight: itemCount > 0 ? Math.round((height - (itemCount - 1) * spacing) / itemCount) : 24

                model: itemCount

                delegate: Rectangle {
                    required property int index
                    width: dailyList.width
                    height: dailyList.dynamicItemHeight
                    radius: Theme.cornerRadius - 2
                    color: root.tileBg

                    property var forecast: root.weather.forecast?.[index + 1] ?? {}

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: root.scaledMargin
                        anchors.rightMargin: root.scaledMargin
                        spacing: root.scaledSpacing

                        StyledText {
                            text: forecast.day || "--"
                            font.pixelSize: forecastRoot.itemFontSize
                            font.weight: Font.Normal
                            color: root.textColor
                            Layout.preferredWidth: forecastRoot.itemFontSize * 5
                        }

                        DIcon {
                            name: WeatherService.getWeatherIcon(forecast.wCode, true)
                            size: forecastRoot.itemIconSize + 2
                            color: root.accentColor
                        }

                        Item {
                            Layout.fillWidth: true
                        }

                        RowLayout {
                            spacing: 1
                            visible: forecast.precipitationProbability > 0

                            DIcon {
                                name: "water_drop"
                                size: forecastRoot.itemIconSize - 6
                                color: "#88C0D0"
                            }

                            StyledText {
                                text: forecast.precipitationProbability + "%"
                                font.pixelSize: forecastRoot.itemFontSize
                                color: "#88C0D0"
                            }
                        }

                        StyledText {
                            text: (WeatherService.formatTemp(forecast.tempMax, true, true) ?? "--") + " ↑"
                            font.pixelSize: forecastRoot.itemFontSize
                            font.weight: Font.Medium
                            color: root.textColor
                            horizontalAlignment: Text.AlignRight
                            Layout.preferredWidth: forecastRoot.itemFontSize * 4
                        }

                        StyledText {
                            text: (WeatherService.formatTemp(forecast.tempMin, true, true) ?? "--") + " ↓"
                            font.pixelSize: forecastRoot.itemFontSize
                            color: root.dimColor
                            horizontalAlignment: Text.AlignRight
                            Layout.preferredWidth: forecastRoot.itemFontSize * 4
                        }
                    }
                }
            }
        }
    }
}
