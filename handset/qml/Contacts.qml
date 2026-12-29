import QtCore
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// Favourites and recent calls first; the full list is one click away. Search covers
// everyone, by name or number. Clicking a person calls them.
ColumnLayout {
    id: root

    required property var backend

    signal dial(string number)

    property bool showAll: false

    // Clicking a section header folds it away; remembered between launches.
    Settings {
        id: folded
        category: "contacts"
        property bool favourites: false
        property bool recent: false
    }

    readonly property var all: backend?.contacts ?? []
    readonly property var favourites: backend?.favourites ?? []
    readonly property var recent: backend?.recent ?? []
    readonly property bool searching: search.text.trim().length > 0
    readonly property bool empty: all.length === 0 && favourites.length === 0 && recent.length === 0
    readonly property var found: {
        const words = fold(search.text).split(/\s+/).filter(w => w.length > 0)
        const digits = search.text.replace(/\D/g, "")
        if (words.length === 0)
            return []
        return all.filter(c => {
            const name = fold(c.name)
            return words.every(w => name.includes(w))
                || (digits.length >= 3 && c.numbers.some(n => n.number.replace(/\D/g, "").includes(digits)))
        })
    }

    // Lower case without accents, so "joao" finds "João".
    function fold(text) {
        return text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
    }

    // The group a name is listed under; contacts.sort_key() sorts the same way.
    function letter(name) {
        const first = fold(name).charAt(0)
        return /^[a-z]$/.test(first) ? first.toUpperCase() : "#"
    }

    // The letters that have contacts, each with where its contacts start in the list.
    readonly property var letters: {
        const result = []
        all.forEach((c, i) => {
            const l = letter(c.name)
            if (result.length === 0 || result[result.length - 1].letter !== l)
                result.push({ letter: l, index: i })
        })
        return result
    }

    // Recent entries carry one number; contacts can have several.
    function numbersOf(person) {
        return person.numbers ?? [{ number: person.number, label: "" }]
    }

    function call(person, anchor) {
        const numbers = numbersOf(person)
        if (numbers.length === 1) {
            root.dial(numbers[0].number)
        } else {
            numberMenu.numbers = numbers
            numberMenu.popup(anchor)
        }
    }

    // Moves the keyboard into the list, for example when the button just used goes away.
    function focusList() {
        list.currentIndex = list.count > 0 ? 0 : -1
        // The list alone would give the focus back to whatever had it last, even a heading.
        const target = list.currentItem ?? list
        target.forceActiveFocus(Qt.TabFocusReason)
    }

    // Up and Down between things that aren't rows go where Tab would.
    function step(from, forward) {
        from.nextItemInFocusChain(forward).forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason)
    }

    // Scrolls to something in the list's header when the keyboard reaches it.
    function reveal(item) {
        const top = item.mapToItem(list.contentItem, 0, 0).y
        if (top < list.contentY)
            list.contentY = top
        else if (top + item.height > list.contentY + list.height)
            list.contentY = top + item.height - list.height
    }

    // "13:44", "Yesterday", "Friday" or a date, like a phone's call log.
    function when(iso) {
        const date = new Date(iso)
        if (isNaN(date))
            return ""
        const day = d => new Date(d.getFullYear(), d.getMonth(), d.getDate())
        const days = Math.round((day(new Date()) - day(date)) / 86400000)
        if (days === 0)
            return date.toLocaleTimeString(Qt.locale(), Locale.ShortFormat)
        if (days === 1)
            return "Yesterday"
        if (days < 7)
            return date.toLocaleDateString(Qt.locale(), "dddd")
        return date.toLocaleDateString(Qt.locale(), Locale.ShortFormat)
    }

    onVisibleChanged: if (visible && !empty) search.forceActiveFocus()

    spacing: Kirigami.Units.largeSpacing

    Kirigami.SearchField {
        id: search
        Layout.fillWidth: true
        visible: root.all.length > 0
        placeholderText: "Search contacts"
        autoAccept: false  // Enter calls the first match, so never accept while typing
        Keys.onDownPressed: if (list.hasHeadings) allContacts.forceActiveFocus(Qt.TabFocusReason); else root.focusList()
        Keys.onEscapePressed: event => {
            if (text.length > 0) clear()
            else if (root.showAll) root.showAll = false
            else event.accepted = false
        }
        onAccepted: if (root.found.length > 0) root.call(root.found[0], search)
    }

    // A way into the full list, and back. Kept outside the list so it never scrolls away.
    QQC2.ItemDelegate {
        id: allContacts
        Layout.fillWidth: true
        visible: !root.showAll && !root.searching && root.all.length > 0
        Keys.onUpPressed: search.forceActiveFocus()
        Keys.onDownPressed: if (root.favourites.length + root.recent.length > 0) root.step(allContacts, true)
        focusPolicy: Qt.StrongFocus  // item delegates are skipped by Tab unless they ask
        Accessible.role: Accessible.Button
        Accessible.name: "All contacts, " + root.all.length
        // Holding Enter must not go on to call the first person once the focus moves to the list.
        Keys.onReturnPressed: event => { if (!event.isAutoRepeat) clicked() }
        Keys.onEnterPressed: event => { if (!event.isAutoRepeat) clicked() }
        onClicked: {
            const hadFocus = activeFocus
            root.showAll = true
            if (hadFocus) root.focusList()
        }

        contentItem: RowLayout {
            spacing: Kirigami.Units.largeSpacing
            Rectangle {
                implicitWidth: Kirigami.Units.gridUnit * 2
                implicitHeight: implicitWidth
                radius: width / 2
                color: Qt.alpha(Kirigami.Theme.highlightColor, 0.18)
                Kirigami.Icon {
                    anchors.centerIn: parent
                    width: Kirigami.Units.iconSizes.small
                    height: width
                    source: "view-pim-contacts"
                    isMask: true
                    color: Kirigami.Theme.highlightColor
                }
            }
            QQC2.Label {
                Layout.fillWidth: true
                text: "All contacts"
            }
            QQC2.Label {
                text: root.all.length
                opacity: 0.6
            }
            Kirigami.Icon {
                implicitWidth: Kirigami.Units.iconSizes.small
                implicitHeight: implicitWidth
                source: "go-next"
                opacity: 0.6
            }
        }
    }

    // In the full list: the way back.
    QQC2.ItemDelegate {
        Layout.fillWidth: true
        visible: root.showAll && !root.searching
        icon.name: "go-previous"
        text: "Favourites and recent"
        focusPolicy: Qt.StrongFocus
        Accessible.role: Accessible.Button
        Accessible.name: text
        Keys.onReturnPressed: event => { if (!event.isAutoRepeat) clicked() }
        Keys.onEnterPressed: event => { if (!event.isAutoRepeat) clicked() }
        onClicked: {
            const hadFocus = activeFocus
            root.showAll = false
            if (hadFocus) search.forceActiveFocus()
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: !root.empty && !(root.searching && root.found.length === 0)
        spacing: 0

        QQC2.ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            // The letter index does the scrollbar's job in the full list.
            QQC2.ScrollBar.vertical.policy: letterIndex.visible ? QQC2.ScrollBar.AlwaysOff : QQC2.ScrollBar.AsNeeded

            ListView {
                id: list
                model: root.searching ? root.found : root.showAll ? root.all : folded.recent ? [] : root.recent
                clip: true
                reuseItems: true
                keyNavigationEnabled: true
                // With favourites and recent calls, Tab goes through the headings first (see recentHeading).
                readonly property bool hasHeadings: !root.showAll && !root.searching
                activeFocusOnTab: !hasHeadings && (count > 0 || activeFocus)
                onModelChanged: positionViewAtBeginning()
                Keys.onUpPressed: event => {
                    if (currentIndex === 0 && hasHeadings) headerItem.recentHeading.forceActiveFocus(Qt.BacktabFocusReason)
                    else if (currentIndex === 0) search.forceActiveFocus()
                    else event.accepted = false
                }

                header: ColumnLayout {
                    readonly property alias recentHeading: recentHeading
                    width: ListView.view.width
                    visible: !root.searching
                    height: visible ? implicitHeight : 0
                    // ListView keeps its scroll position when the header grows (favourites
                    // arriving, or coming back from the full list), which hides the header.
                    onHeightChanged: list.positionViewAtBeginning()
                    spacing: 0

                    Kirigami.ListSectionHeader {
                        id: favouritesHeading
                        Layout.fillWidth: true
                        visible: !root.showAll && root.favourites.length > 0
                        Keys.onUpPressed: if (allContacts.visible) root.step(favouritesHeading, false)
                        Keys.onDownPressed: if (grid.visible || recentHeading.visible) root.step(favouritesHeading, true)
                        text: "Favourites"
                        Accessible.role: Accessible.Button
                        Accessible.name: text
                        Accessible.description: folded.favourites ? "Expand" : "Collapse"
                        activeFocusOnTab: true
                        onActiveFocusChanged: if (activeFocus) root.reveal(this)
                        Keys.onReturnPressed: event => { if (!event.isAutoRepeat) clicked() }
                        Keys.onEnterPressed: event => { if (!event.isAutoRepeat) clicked() }
                        onClicked: {
                            const hadFocus = activeFocus
                            folded.favourites = !folded.favourites
                            // A refilled list focuses its first row, where another Enter would call someone.
                            if (hadFocus) Qt.callLater(() => forceActiveFocus())
                        }
                        Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.small
                            implicitHeight: implicitWidth
                            source: folded.favourites ? "arrow-down" : "arrow-up"
                            opacity: 0.6
                        }
                    }

                    GridLayout {
                        id: grid
                        readonly property real tile: Kirigami.Units.gridUnit * 4.5
                        Layout.fillWidth: true
                        Layout.topMargin: Kirigami.Units.smallSpacing
                        Layout.bottomMargin: Kirigami.Units.largeSpacing
                        visible: !root.showAll && !folded.favourites && root.favourites.length > 0
                        columns: Math.max(1, Math.floor(width / tile))
                        rowSpacing: Kirigami.Units.largeSpacing
                        columnSpacing: 0

                        function focusTile(index) {
                            if (index < 0)
                                favouritesHeading.forceActiveFocus(Qt.BacktabFocusReason)
                            else if (index < tiles.count)
                                tiles.itemAt(index).forceActiveFocus(Qt.TabFocusReason)
                            else if (recentHeading.visible)
                                recentHeading.forceActiveFocus(Qt.TabFocusReason)
                        }

                        Repeater {
                            id: tiles
                            model: root.favourites

                            delegate: QQC2.AbstractButton {
                                id: tile
                                required property var modelData
                                required property int index
                                Keys.onLeftPressed: if (index > 0) grid.focusTile(index - 1)
                                Keys.onRightPressed: if (index < tiles.count - 1) grid.focusTile(index + 1)
                                Keys.onUpPressed: grid.focusTile(index - grid.columns)
                                Keys.onDownPressed: {
                                    // From above a short last row, go to its last person.
                                    const lastRow = Math.floor((tiles.count - 1) / grid.columns)
                                    const below = index + grid.columns
                                    grid.focusTile(Math.floor(index / grid.columns) < lastRow
                                                   ? Math.min(below, tiles.count - 1) : tiles.count)
                                }
                                Layout.fillWidth: true
                                implicitHeight: content.implicitHeight + Kirigami.Units.smallSpacing * 2
                                Accessible.name: "Call " + modelData.name
                                Keys.onReturnPressed: event => { if (!event.isAutoRepeat) clicked() }
                                Keys.onEnterPressed: event => { if (!event.isAutoRepeat) clicked() }
                                onClicked: root.call(modelData, tile)
                                onActiveFocusChanged: if (activeFocus) root.reveal(tile)

                                background: Rectangle {
                                    radius: Kirigami.Units.cornerRadius * 2
                                    color: tile.down ? Kirigami.Theme.alternateBackgroundColor
                                         : tile.hovered ? Qt.alpha(Kirigami.Theme.alternateBackgroundColor, 0.6)
                                         : "transparent"
                                    border.width: tile.visualFocus ? 2 : 0
                                    border.color: Kirigami.Theme.focusColor
                                }

                                contentItem: ColumnLayout {
                                    id: content
                                    spacing: Kirigami.Units.smallSpacing
                                    Avatar {
                                        name: tile.modelData.name
                                        Layout.alignment: Qt.AlignHCenter
                                        Layout.preferredWidth: Kirigami.Units.gridUnit * 3
                                        Layout.preferredHeight: Layout.preferredWidth
                                    }
                                    QQC2.Label {
                                        Layout.fillWidth: true
                                        Layout.maximumWidth: grid.tile
                                        Layout.alignment: Qt.AlignHCenter
                                        text: tile.modelData.name.split(/\s+/)[0]
                                        font: Kirigami.Theme.smallFont
                                        horizontalAlignment: Text.AlignHCenter
                                        elide: Text.ElideRight
                                    }
                                }
                            }
                        }
                    }

                    Kirigami.ListSectionHeader {
                        id: recentHeading
                        Layout.fillWidth: true
                        visible: !root.showAll && root.recent.length > 0
                        Keys.onUpPressed: if (favouritesHeading.visible || allContacts.visible) root.step(recentHeading, false)
                        Keys.onDownPressed: if (list.count > 0) root.focusList()
                        Keys.onTabPressed: event => {
                            if (list.count > 0) root.focusList()
                            else event.accepted = false
                        }
                        text: "Recent"
                        Accessible.role: Accessible.Button
                        Accessible.name: text
                        Accessible.description: folded.recent ? "Expand" : "Collapse"
                        activeFocusOnTab: true
                        onActiveFocusChanged: if (activeFocus) root.reveal(this)
                        Keys.onReturnPressed: event => { if (!event.isAutoRepeat) clicked() }
                        Keys.onEnterPressed: event => { if (!event.isAutoRepeat) clicked() }
                        onClicked: {
                            const hadFocus = activeFocus
                            folded.recent = !folded.recent
                            // A refilled list focuses its first row, where another Enter would call someone.
                            if (hadFocus) Qt.callLater(() => forceActiveFocus())
                        }
                        Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.small
                            implicitHeight: implicitWidth
                            source: folded.recent ? "arrow-down" : "arrow-up"
                            opacity: 0.6
                        }
                    }
                }

                delegate: ColumnLayout {
                    id: row

                    required property var modelData
                    required property int index
                    readonly property var numbers: root.numbersOf(modelData)
                    readonly property bool isCall: modelData.when !== undefined
                    readonly property bool missed: modelData.kind === "missed"
                    readonly property bool firstOfLetter: index === 0
                        || root.letter(root.all[index - 1]?.name ?? "") !== root.letter(modelData.name)

                    width: ListView.view.width
                    spacing: 0

                    // The list focuses the whole row, which screen readers can't read and which
                    // never sees Enter; hand the focus on to the button inside.
                    onActiveFocusChanged: if (activeFocus && !item.activeFocus) item.forceActiveFocus(Qt.TabFocusReason)

                    Kirigami.ListSectionHeader {
                        Layout.fillWidth: true
                        visible: root.showAll && !root.searching && row.firstOfLetter
                        text: root.letter(row.modelData.name)
                    }

                    QQC2.ItemDelegate {
                        id: item
                        Layout.fillWidth: true
                        highlighted: row.ListView.isCurrentItem && list.activeFocus
                        Accessible.name: (row.modelData.name || row.numbers[0].number) + ", " + subtitle.text
                        Accessible.description: "Call"
                        onClicked: root.call(row.modelData, button)
                        Keys.onReturnPressed: event => { if (!event.isAutoRepeat) root.call(row.modelData, button) }
                        Keys.onEnterPressed: event => { if (!event.isAutoRepeat) root.call(row.modelData, button) }
                        // The headings come after the rows in Qt's own order, so Tab would go back up.
                        Keys.onTabPressed: event => {
                            if (list.hasHeadings)
                                list.headerItem.recentHeading.nextItemInFocusChain(true).forceActiveFocus(Qt.TabFocusReason)
                            else event.accepted = false
                        }
                        Keys.onBacktabPressed: event => {
                            if (list.hasHeadings) list.headerItem.recentHeading.forceActiveFocus(Qt.BacktabFocusReason)
                            else event.accepted = false
                        }

                        contentItem: RowLayout {
                            spacing: Kirigami.Units.largeSpacing

                            Avatar {
                                name: row.modelData.name
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0

                                QQC2.Label {
                                    Layout.fillWidth: true
                                    text: row.modelData.name || row.numbers[0].number
                                    color: row.missed ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
                                    elide: Text.ElideRight
                                }
                                RowLayout {
                                    spacing: Kirigami.Units.smallSpacing
                                    Kirigami.Icon {
                                        visible: row.isCall
                                        implicitWidth: Kirigami.Units.iconSizes.small * 0.8
                                        implicitHeight: implicitWidth
                                        source: row.missed ? "call-missed"
                                              : row.modelData.kind === "dialed" ? "call-outgoing" : "call-incoming"
                                        isMask: true
                                        color: row.missed ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
                                        opacity: row.missed ? 1 : 0.7
                                    }
                                    QQC2.Label {
                                        id: subtitle
                                        Layout.fillWidth: true
                                        text: row.isCall
                                            ? (row.modelData.name ? row.numbers[0].number + " · " : "") + root.when(row.modelData.when)
                                            : row.numbers[0].label + " · " + row.numbers[0].number
                                              + (row.numbers.length > 1 ? "  +" + (row.numbers.length - 1) : "")
                                        font: Kirigami.Theme.smallFont
                                        opacity: 0.7
                                        elide: Text.ElideRight
                                    }
                                }
                            }

                            QQC2.ToolButton {
                                id: button
                                icon.name: "call-start"
                                icon.color: Kirigami.Theme.positiveTextColor
                                display: QQC2.AbstractButton.IconOnly
                                text: "Call " + (row.modelData.name || row.numbers[0].number)
                                focusPolicy: Qt.NoFocus
                                opacity: item.hovered || item.highlighted ? 1 : 0.55
                                onClicked: root.call(row.modelData, button)
                            }
                        }
                    }
                }
            }
        }

        // A–Z along the side of the full list, like a phone's: tap or drag over a letter to
        // jump to its first contact.
        Item {
            id: letterIndex
            Layout.fillHeight: true
            implicitWidth: Kirigami.Units.gridUnit * 1.5
            visible: root.showAll && !root.searching && root.letters.length > 1

            readonly property real cell: Math.min(height / Math.max(1, root.letters.length),
                                                  Kirigami.Units.gridUnit * 1.4)
            readonly property real firstY: (height - cell * root.letters.length) / 2
            property string pressedLetter: ""
            property real pressedY: 0
            // The letter of the contact at the top of the list, highlighted while scrolling.
            readonly property string currentLetter: {
                const i = list.indexAt(0, list.contentY + 1)
                return i >= 0 && root.all[i] ? root.letter(root.all[i].name) : ""
            }

            function jump(i) {
                const entry = root.letters[i]
                pressedLetter = entry.letter
                list.positionViewAtIndex(entry.index, ListView.Beginning)
            }

            function jumpAt(y) {
                const i = Math.floor((y - firstY) / cell)
                jump(Math.max(0, Math.min(root.letters.length - 1, i)))
            }

            Rectangle {
                anchors.fill: parent
                anchors.margins: 2
                radius: width / 2
                color: Qt.alpha(Kirigami.Theme.textColor, 0.08)
                visible: letterIndex.pressedLetter !== ""
            }

            Repeater {
                model: root.letters

                delegate: QQC2.Label {
                    required property var modelData
                    required property int index
                    readonly property bool active: modelData.letter === (letterIndex.pressedLetter || letterIndex.currentLetter)
                    y: letterIndex.firstY + index * letterIndex.cell
                    width: letterIndex.width
                    height: letterIndex.cell
                    text: modelData.letter
                    font.pointSize: Kirigami.Theme.smallFont.pointSize
                    font.weight: active ? Font.Bold : Font.Normal
                    color: active ? Kirigami.Theme.highlightColor : Kirigami.Theme.textColor
                    opacity: active ? 1 : 0.6
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    Accessible.role: Accessible.Button
                    Accessible.name: modelData.letter === "#" ? "Jump to other names"
                                                              : "Jump to " + modelData.letter
                    Accessible.onPressAction: letterIndex.jump(index)
                }
            }

            MouseArea {
                anchors.fill: parent
                preventStealing: true  // dragging down the letters must not scroll the list
                onPressed: mouse => { letterIndex.pressedY = mouse.y; letterIndex.jumpAt(mouse.y) }
                onPositionChanged: mouse => {
                    if (!pressed) return
                    letterIndex.pressedY = Math.max(0, Math.min(height, mouse.y))
                    letterIndex.jumpAt(mouse.y)
                }
                onReleased: letterIndex.pressedLetter = ""
                onCanceled: letterIndex.pressedLetter = ""
            }

            // The letter under the finger, shown big beside the index since the finger hides it.
            Rectangle {
                readonly property real size: Kirigami.Units.gridUnit * 3.5
                visible: letterIndex.pressedLetter !== ""
                width: size
                height: size
                radius: size / 2
                x: -size - Kirigami.Units.largeSpacing
                y: Math.max(0, Math.min(letterIndex.height - size, letterIndex.pressedY - size / 2))
                color: Kirigami.Theme.highlightColor

                QQC2.Label {
                    anchors.centerIn: parent
                    text: letterIndex.pressedLetter
                    font.pointSize: Kirigami.Theme.defaultFont.pointSize * 2
                    font.weight: Font.Bold
                    color: Kirigami.Theme.highlightedTextColor
                }
            }
        }
    }

    // Asks which number to call, for people with more than one.
    QQC2.Menu {
        id: numberMenu
        property var numbers: []
        Repeater {
            model: numberMenu.numbers
            QQC2.MenuItem {
                required property var modelData
                text: modelData.label + "\t" + modelData.number
                Accessible.name: text
                icon.name: "call-start"
                onTriggered: root.dial(modelData.number)
            }
        }
    }

    Kirigami.PlaceholderMessage {
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: root.empty || (root.searching && root.found.length === 0)
        icon.name: root.searching ? "edit-find" : "view-pim-contacts"
        text: root.searching ? "No contacts found"
            : !(root.backend?.useContacts ?? true) ? "Contacts are off"
            : root.backend?.syncingContacts ? "Getting your contacts…" : "No contacts yet"
        explanation: root.searching || root.backend?.syncingContacts ? ""
            : !(root.backend?.useContacts ?? true) ? "Handset shows numbers only, and keeps no contacts on this PC."
            : "To call people by name, allow contact sharing for this PC in your phone's Bluetooth settings. Calls work without it."
        helpfulAction: Kirigami.Action {
            text: "Get Contacts"
            icon.name: "view-refresh"
            visible: root.empty && !(root.backend?.syncingContacts ?? true)
            onTriggered: root.backend.setUseContacts(true)  // also turns contacts back on
        }

        QQC2.BusyIndicator {
            Layout.alignment: Qt.AlignHCenter
            visible: root.empty && (root.backend?.syncingContacts ?? false)
            running: visible
        }
    }
}
