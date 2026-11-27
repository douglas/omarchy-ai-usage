import QtQuick
import QtQuick.Window
import Quickshell
import qs.Commons
import qs.Ui
import "Model.js" as Model

// Details panel: one card per provider, one meter per metric. All state lives
// on the bar widget injected as hostWidget.
Panel {
  id: root
  moduleName: "io.github.douglas.ai-usage"
  ipcTarget: "io.github.douglas.ai-usage"
  manageIpc: false

  property var anchorItem: null
  property var hostWidget: null
  property double nowMs: Date.now()
  property bool settingsOpen: false
  property string tab: "limits"
  readonly property var barIdentity: hostWidget || root

  readonly property var rows: hostWidget ? hostWidget.displayRows : []
  readonly property bool refreshing: hostWidget ? hostWidget.refreshing : false
  readonly property string refreshedAt: hostWidget ? hostWidget.refreshedAt : ""
  readonly property bool localUsage: hostWidget ? hostWidget.localUsage === true : false
  readonly property color contentForeground: bar ? bar.barForeground : Color.foreground
  readonly property string contentFontFamily: bar ? bar.fontFamily : Style.font.family
  readonly property color dimForeground: Qt.darker(contentForeground, 1.5)

  function open() {
    root.settingsOpen = false
    root.tab = "limits"
    root.nowMs = Date.now()
    usageView.resetView()
    if (hostWidget && hostWidget.refreshIfStale)
      hostWidget.refreshIfStale()
    root.controller.show()
  }

  function showSettings(show) {
    root.settingsOpen = show
    scroll.contentY = 0
    backButton.forceActiveFocus()
  }

  onOpenedChanged: if (!opened)
    root.settingsOpen = false

  function switchPanel(direction) {
    if (root.bar && typeof root.bar.switchPanelFrom === "function")
      return root.bar.switchPanelFrom(root.barIdentity, direction)
    return false
  }

  function revealItem(item) {
    if (!item || !item.visible) return
    var position = item.mapToItem(content, 0, 0).y
    if (position < scroll.contentY) scroll.contentY = position
    else if (position + item.height > scroll.contentY + scroll.height)
      scroll.contentY = Math.min(Math.max(0, scroll.contentHeight - scroll.height), position + item.height - scroll.height)
  }

  // Keeps the reset countdowns live; Date.now() alone gives no binding dependency.
  Timer {
    interval: 30000
    repeat: true
    running: root.opened
    onTriggered: root.nowMs = Date.now()
  }

  KeyboardPanel {
    id: panel
    anchorItem: root.anchorItem
    owner: root.barIdentity
    bar: root.bar
    open: root.opened
    focusTarget: keyCatcher
    contentWidth: panel.fittedContentWidth(Style.space(340))
    contentHeight: panel.fittedContentHeight(header.height + Style.space(32) + (tabBar.visible ? tabBar.height : 0) + (root.settingsOpen ? settingsContent.implicitHeight : content.implicitHeight), Math.floor(panel.screenH * 0.6))

    PanelKeyCatcher {
      id: keyCatcher
      anchors.fill: parent
      blocked: root.settingsOpen
      Keys.onEscapePressed: root.close()
      onCloseRequested: root.close()
      onTabRequested: function (direction) {
        root.switchPanel(direction)
      }
      onMoveRequested: function (dx, dy) {
        if (!usageView.visible) return
        // A focused child consumes Return/Space before the catcher sees them.
        keyCatcher.forceActiveFocus()
        usageView.moveCursor(dx, dy)
        root.revealItem(usageView.cursorItem)
      }
      onTextKey: function (text) {
        if (text === "r" && root.hostWidget && root.hostWidget.refresh) root.hostWidget.refresh()
      }
      onActivateRequested: {
        if (usageView.visible && usageView.cursorActive && usageView.activateCursor()) return
        root.showSettings(true)
      }

      Column {
        anchors.fill: parent
        width: parent.width
        spacing: Style.space(16)

        Item {
          id: header
          width: parent.width
          height: Math.max(titleColumn.implicitHeight, headerActions.implicitHeight)

          Column {
            id: titleColumn
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            spacing: Style.space(4)

            Text {
              textFormat: Text.PlainText
              text: root.settingsOpen ? "Settings" : "AI subscription usage"
              color: root.contentForeground
              font.family: root.contentFontFamily
              font.pixelSize: Style.font.subtitle
              font.bold: true
            }

            Text {
              textFormat: Text.PlainText
              id: updatedText
              visible: !root.settingsOpen && (root.refreshedAt !== "" || root.refreshing)
              text: {
                var mtdUsd = root.hostWidget && root.hostWidget.usage && root.hostWidget.usage.windows && root.hostWidget.usage.windows.mtd
                  ? Number(root.hostWidget.usage.windows.mtd.costUsd || 0) : 0
                var base = root.refreshing ? "refreshing…" : "Updated " + Model.updatedText(root.refreshedAt, root.nowMs)
                return mtdUsd > 0 ? ("MTD " + Model.formatUsd(mtdUsd) + " · " + base) : base
              }
              color: root.dimForeground
              font.family: root.contentFontFamily
              font.pixelSize: Style.font.caption

              HoverHandler {
                id: updatedHover
              }

              PanelToolTip {
                visible: updatedHover.hovered && !root.refreshing && Model.clockText(root.refreshedAt) !== ""
                text: "Updated at " + Model.clockText(root.refreshedAt)
                fontFamily: root.contentFontFamily
              }
            }
          }

          Row {
            id: headerActions
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: Style.space(4)
            PanelActionButton {
              iconText: "󰑐"
              tooltipText: "Refresh now"
              visible: !root.settingsOpen
              foreground: root.contentForeground
              fontFamily: root.contentFontFamily
              focusable: true
              onClicked: if (root.hostWidget && root.hostWidget.refresh) root.hostWidget.refresh()
            }
            PanelActionButton {
              id: backButton
              iconText: root.settingsOpen ? "←" : "󰒓"
              tooltipText: root.settingsOpen ? "Back to usage" : "Settings"
              foreground: root.contentForeground
              fontFamily: root.contentFontFamily
              focusable: true
              onClicked: root.showSettings(!root.settingsOpen)
            }
            PanelActionButton {
              iconText: "×"
              tooltipText: "Close"
              fontSize: Style.font.icon + 3
              size: Math.max(Style.space(22), Style.font.icon + Style.spacing.sm * 2)
              foreground: root.contentForeground
              fontFamily: root.contentFontFamily
              focusable: true
              onClicked: root.close()
            }
          }
        }

        Column {
          width: parent.width

          Row {
            id: tabBar
            readonly property var options: [
              { value: "limits", label: "Limits" },
              { value: "usage", label: "Usage" }
            ]
            readonly property string value: root.tab
            signal changed(string value)

            visible: root.localUsage && !root.settingsOpen
            spacing: Style.space(16)
            onChanged: function (value) {
              root.tab = value
            }

            Repeater {
              model: tabBar.options

              delegate: Item {
                id: tabItem
                required property var modelData
                readonly property bool selected: modelData.value === tabBar.value
                width: tabLabel.implicitWidth
                height: tabLabel.implicitHeight + Style.space(8)
                activeFocusOnTab: true
                Accessible.role: Accessible.PageTab
                Accessible.name: modelData.label
                Keys.onReturnPressed: tabBar.changed(modelData.value)
                Keys.onSpacePressed: tabBar.changed(modelData.value)

                Text {
                  textFormat: Text.PlainText
                  id: tabLabel
                  text: tabItem.modelData.label
                  color: tabItem.selected || tabMouse.containsMouse || tabItem.activeFocus ? root.contentForeground : root.dimForeground
                  font.family: root.contentFontFamily
                  font.pixelSize: Style.font.body
                  font.bold: tabItem.selected
                }

                Rectangle {
                  anchors.bottom: parent.bottom
                  width: parent.width
                  height: 2
                  visible: tabItem.selected
                  color: root.contentForeground
                }

                MouseArea {
                  id: tabMouse
                  anchors.fill: parent
                  hoverEnabled: true
                  cursorShape: Qt.PointingHandCursor
                  onClicked: tabBar.changed(tabItem.modelData.value)
                }
              }
            }
          }

          PanelSeparator {
            width: parent.width
            foreground: root.contentForeground
          }
        }

        Flickable {
          id: scroll
          width: parent.width
          height: Math.max(0, parent.height - y)
          contentWidth: width
          contentHeight: root.settingsOpen ? settingsContent.implicitHeight : content.implicitHeight
          clip: true
          boundsBehavior: Flickable.StopAtBounds

          Loader {
            id: settingsContent
            width: scroll.width
            visible: root.settingsOpen
            active: root.hostWidget !== null
            sourceComponent: Settings {
              hostWidget: root.hostWidget
              foreground: root.contentForeground
              fontFamily: root.contentFontFamily
            }
          }

          Column {
            id: content
            width: scroll.width
            visible: !root.settingsOpen
            spacing: Style.space(16)

            Column {
              id: limitsTab
              width: parent.width
              visible: !root.localUsage || root.tab === "limits"
              spacing: Style.space(16)

              Text {
                textFormat: Text.PlainText
                visible: root.rows.length === 0
                width: parent.width
                text: root.hostWidget && root.hostWidget.enabledProviders.length === 0 ? "No providers enabled" : root.refreshing ? "Loading…" : "No usage data yet"
                color: root.dimForeground
                font.family: root.contentFontFamily
                font.pixelSize: Style.font.body
              }

              Button {
                visible: root.hostWidget && root.hostWidget.enabledProviders.length === 0
                text: "Open settings"
                foreground: root.contentForeground
                fontFamily: root.contentFontFamily
                focusable: true
                onClicked: root.showSettings(true)
              }

              Repeater {
                model: root.rows

                delegate: Column {
                  id: card
                  required property var modelData
                  required property int index
                  readonly property var mtdInfo: Model.mtdForProvider(root.hostWidget ? root.hostWidget.usage : null, card.modelData.provider)
                  readonly property bool hasMtd: !!mtdInfo && (mtdInfo.costUsd > 0 || mtdInfo.models.length > 0)
                  property bool mtdExpanded: false
                  readonly property var visibleMtdModels: mtdInfo ? (mtdExpanded ? mtdInfo.models : mtdInfo.models.slice(0, 6)) : []
                  readonly property int extraMtdModels: mtdInfo ? Math.max(0, mtdInfo.models.length - 6) : 0
                  width: content.width
                  spacing: Style.space(8)

                  PanelSeparator {
                    visible: card.index > 0
                    foreground: root.contentForeground
                  }

                  Item {
                    width: parent.width
                    height: nameText.implicitHeight

                    Image {
                      id: nameLogo
                      anchors.left: parent.left
                      anchors.verticalCenter: nameText.verticalCenter
                      width: nameText.implicitHeight
                      height: width
                      fillMode: Image.PreserveAspectFit
                      sourceSize: Qt.size(-1, height * 2)
                      source: Qt.resolvedUrl("assets/" + Model.panelLogo(card.modelData.provider))
                    }

                    Text {
                      textFormat: Text.PlainText
                      id: nameText
                      anchors.left: nameLogo.right
                      anchors.leftMargin: Style.space(8)
                      text: card.modelData.name + (card.hasMtd ? " (MTD)" : "")
                      color: root.contentForeground
                      font.family: root.contentFontFamily
                      font.pixelSize: Style.font.subtitle
                      font.bold: true
                    }

                    Text {
                      textFormat: Text.PlainText
                      anchors.right: parent.right
                      anchors.verticalCenter: nameText.verticalCenter
                      text: card.hasMtd ? Model.formatUsd(card.mtdInfo.costUsd) : Model.planText(card.modelData)
                      color: card.hasMtd ? root.contentForeground : root.dimForeground
                      font.family: root.contentFontFamily
                      font.pixelSize: card.hasMtd ? Style.font.subtitle : Style.font.caption
                      font.bold: card.hasMtd
                    }
                  }

                  Column {
                    visible: card.visibleMtdModels.length > 0
                    width: parent.width
                    leftPadding: Style.space(22)
                    topPadding: Style.space(2)
                    bottomPadding: Style.space(4)
                    spacing: Style.space(3)

                    Repeater {
                      model: card.visibleMtdModels
                      delegate: Item {
                        required property var modelData
                        width: parent.width - parent.leftPadding
                        implicitHeight: Math.max(mtdModelName.implicitHeight, mtdModelCost.implicitHeight)

                        Text {
                          id: mtdModelName
                          textFormat: Text.PlainText
                          anchors.left: parent.left
                          anchors.right: mtdModelCost.left
                          anchors.rightMargin: Style.space(8)
                          anchors.verticalCenter: parent.verticalCenter
                          text: "• " + String(modelData.name || "unknown")
                          color: root.dimForeground
                          font.family: root.contentFontFamily
                          font.pixelSize: Style.font.caption
                          elide: Text.ElideRight
                        }

                        Text {
                          id: mtdModelCost
                          textFormat: Text.PlainText
                          anchors.right: parent.right
                          anchors.verticalCenter: parent.verticalCenter
                          text: Model.formatUsd(modelData.costUsd)
                          color: root.contentForeground
                          font.family: root.contentFontFamily
                          font.pixelSize: Style.font.caption
                        }
                      }
                    }

                    Text {
                      visible: card.extraMtdModels > 0
                      textFormat: Text.PlainText
                      text: card.mtdExpanded
                        ? "• Show less"
                        : ("• +" + card.extraMtdModels + (card.extraMtdModels === 1 ? " more model" : " more models"))
                      color: root.dimForeground
                      font.family: root.contentFontFamily
                      font.pixelSize: Style.font.caption

                      MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: card.mtdExpanded = !card.mtdExpanded
                      }
                    }
                  }

                  Text {
                    textFormat: Text.PlainText
                    id: statusLine
                    visible: !card.hasMtd && Model.statusText(card.modelData) !== ""
                    width: parent.width
                    text: Model.statusText(card.modelData)
                    color: root.dimForeground
                    font.family: root.contentFontFamily
                    font.pixelSize: Style.font.caption
                    wrapMode: Text.WordWrap

                    HoverHandler {
                      id: statusHover
                    }

                    PanelToolTip {
                      visible: statusHover.hovered && Model.statusDetail(card.modelData) !== statusLine.text
                      text: Model.statusDetail(card.modelData)
                      fontFamily: root.contentFontFamily
                    }
                  }

                  Text {
                    textFormat: Text.PlainText
                    visible: !card.hasMtd && Model.statusHint(card.modelData) !== ""
                    width: parent.width
                    text: Model.statusHint(card.modelData)
                    color: root.dimForeground
                    font.family: root.contentFontFamily
                    font.pixelSize: Style.font.caption
                    wrapMode: Text.WordWrap
                  }

                  Repeater {
                    model: card.modelData.metrics

                    delegate: Column {
                      id: metric
                      required property var modelData
                      readonly property bool hiddenPlaceholder: String(metric.modelData.label || "") === "MTD spend"
                        || (String(metric.modelData.label || "").indexOf("Claude/GPT") === 0 && Number(metric.modelData.percent || 0) === 0)
                      readonly property real usedFrac: Math.min(1, Math.max(0, Number(metric.modelData.percent || 0) / 100))
                      readonly property real remainingFrac: Math.min(1, Math.max(0, 1.0 - usedFrac))
                      readonly property color statusColor: remainingFrac < 0.2
                        ? "#f38ba8"
                        : (remainingFrac < 0.4 ? "#f9e2af" : "#a6e3a1")
                      readonly property string headingText: {
                        var raw = String(metric.modelData.label || "")
                        if (raw === "Session" || raw === "Gemini") return "Five Hour Limit Remaining"
                        if (raw === "Weekly" || raw === "Gemini Weekly") return "Weekly Limit Remaining"
                        return raw + " Remaining"
                      }
                      visible: !hiddenPlaceholder
                      width: card.width
                      spacing: Style.space(4)

                      Text {
                        textFormat: Text.PlainText
                        width: parent.width
                        text: metric.headingText
                        color: root.contentForeground
                        font.family: root.contentFontFamily
                        font.pixelSize: Style.font.caption
                        font.bold: true
                        elide: Text.ElideRight
                      }

                      Item {
                        width: parent.width
                        implicitHeight: Math.max(Style.space(8), pctLabel.implicitHeight)

                        Rectangle {
                          anchors.left: parent.left
                          anchors.right: pctLabel.left
                          anchors.rightMargin: Style.space(10)
                          anchors.verticalCenter: parent.verticalCenter
                          height: Style.space(7)
                          radius: height / 2
                          color: Qt.rgba(root.contentForeground.r, root.contentForeground.g, root.contentForeground.b, 0.14)

                          Rectangle {
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            width: Math.max(metric.remainingFrac > 0 ? height : 0, parent.width * metric.remainingFrac)
                            radius: height / 2
                            color: metric.statusColor

                            Behavior on width {
                              NumberAnimation {
                                duration: 220
                                easing.type: Easing.OutCubic
                              }
                            }
                          }
                        }

                        Text {
                          id: pctLabel
                          textFormat: Text.PlainText
                          anchors.right: parent.right
                          anchors.verticalCenter: parent.verticalCenter
                          width: Style.space(48)
                          horizontalAlignment: Text.AlignRight
                          text: (metric.remainingFrac * 100).toFixed(1) + "%"
                          color: root.dimForeground
                          font.family: root.contentFontFamily
                          font.pixelSize: Style.font.caption
                        }
                      }

                      Text {
                        textFormat: Text.PlainText
                        visible: metric.modelData.resetsAt !== ""
                        width: parent.width
                        text: "Refreshes in " + Model.resetText(metric.modelData.resetsAt, root.nowMs)
                        color: metric.statusColor
                        font.family: root.contentFontFamily
                        font.pixelSize: Style.font.caption
                      }
                    }
                  }
                }
              }

              Button {
                visible: {
                  var list = root.rows || []
                  for (var i = 0; i < list.length; i++) {
                    var row = list[i]
                    if (Model.mtdForProvider(root.hostWidget ? root.hostWidget.usage : null, row.provider)) continue
                    if (row.status === "not-signed-in" || row.status === "expired") return true
                  }
                  return false
                }
                text: "Troubleshooting"
                iconText: "↗"
                tooltipText: Model.TROUBLESHOOTING_URL
                foreground: root.contentForeground
                fontFamily: root.contentFontFamily
                focusable: true
                onClicked: Qt.openUrlExternally(Model.TROUBLESHOOTING_URL)
              }
            }

            LocalUsage {
              id: usageView
              width: parent.width
              visible: root.localUsage && root.tab === "usage"
              hostWidget: root.hostWidget
              foreground: root.contentForeground
              fontFamily: root.contentFontFamily
              onOpenSettingsRequested: root.showSettings(true)
            }
          }
        }
      }
    }
  }

  Connections {
    target: keyCatcher.Window.window
    function onActiveFocusItemChanged() {
      var item = keyCatcher.Window.window.activeFocusItem
      if (!root.settingsOpen || !item)
        return
      var ancestor = item
      while (ancestor && ancestor !== settingsContent)
        ancestor = ancestor.parent
      if (!ancestor)
        return
      root.revealItem(item)
    }
  }

  Connections {
    target: usageView.cursorItem
    function onYChanged() { root.revealItem(usageView.cursorItem) }
    function onHeightChanged() { root.revealItem(usageView.cursorItem) }
  }
}
