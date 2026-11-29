import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// Calls recorded on this PC, newest first. Clicking one plays it in the default player.
ColumnLayout {
    id: root

    required property var backend

    readonly property var items: backend?.recordings ?? []
    property string pendingDelete: ""

    function duration(seconds) {
        const pad = n => String(n).padStart(2, "0")
        return Math.floor(seconds / 60) + ":" + pad(seconds % 60)
    }

    Kirigami.PlaceholderMessage {
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: root.items.length === 0
        icon.name: "media-record"
        text: "No recordings yet"
        explanation: "Tap Record during a call to save it here. Check that everyone on the call is fine with it."
    }

    ListView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: root.items.length > 0
        clip: true
        model: root.items

        delegate: QQC2.ItemDelegate {
            id: row
            required property var modelData
            width: ListView.view.width
            onClicked: root.backend.openRecording(modelData.path)

            contentItem: RowLayout {
                spacing: Kirigami.Units.smallSpacing

                Kirigami.Icon {
                    source: "media-playback-start"
                    Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
                    Layout.preferredHeight: Layout.preferredWidth
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    QQC2.Label {
                        Layout.fillWidth: true
                        text: row.modelData.caller
                        elide: Text.ElideRight
                    }
                    QQC2.Label {
                        text: row.modelData.when + " · " + root.duration(row.modelData.seconds)
                        opacity: 0.7
                        font: Kirigami.Theme.smallFont
                    }
                }
                QQC2.ToolButton {
                    icon.name: "edit-delete"
                    text: "Delete"
                    display: QQC2.AbstractButton.IconOnly
                    onClicked: {
                        root.pendingDelete = row.modelData.path
                        deleteDialog.open()
                    }
                    QQC2.ToolTip.text: text
                    QQC2.ToolTip.visible: hovered
                }
            }
        }
    }

    QQC2.Button {
        Layout.alignment: Qt.AlignHCenter
        text: "Open Folder"
        icon.name: "folder-open"
        onClicked: root.backend.openRecordingsFolder()
    }

    Kirigami.PromptDialog {
        id: deleteDialog
        title: "Delete Recording"
        subtitle: "This can't be undone."
        standardButtons: Kirigami.Dialog.Cancel
        customFooterActions: [
            Kirigami.Action {
                text: "Delete"
                icon.name: "edit-delete"
                onTriggered: {
                    root.backend.deleteRecording(root.pendingDelete)
                    deleteDialog.close()
                }
            }
        ]
    }
}
