// Ankimon's update windows: the prompt for a new release or branch, the
// progress bar at its bottom, and the version release notes.
//
// Python fills the page in through the window.* handlers below and receives
// the button clicks back over the `updates` web-channel bridge. The page is
// stateless between pushes: Python owns the whole flow.

(function () {
    'use strict';

    const $ = (id) => document.getElementById(id);
    let bridge = null;

    function setSwitch(button, on) {
        button.setAttribute('aria-checked', on ? 'true' : 'false');
        button.querySelector('span').textContent = on ? 'On' : 'Off';
    }

    // The snooze choice is mirrored to Python as soon as it changes, so every
    // way of dismissing the window (Later, the title-bar X) defers with it.
    function toggleSnooze() {
        const box = $('update-snooze');
        const on = box.getAttribute('aria-checked') !== 'true';
        setSwitch(box, on);
        bridge?.setSnooze?.(on);
    }

    // One commit, the way the Update Manager lists them: the message opens
    // the commit on GitHub, the short sha sits on the right.
    function renderCommits(commits) {
        const list = document.createElement('ul');
        list.className = 'commits';
        for (const commit of commits || []) {
            const item = document.createElement('li');
            item.className = 'px-row';
            const sha = String(commit.sha || '');
            const code = document.createElement('code');
            code.textContent = sha;
            if (/^[\da-f]{7,40}$/i.test(sha)) {
                const link = document.createElement('a');
                link.className = 'px-name commit-link';
                link.href = `https://github.com/h0tp-ftw/ankimon/commit/${encodeURIComponent(sha)}`;
                link.textContent = commit.message || sha;
                item.append(link, code);
            } else {
                item.append(document.createTextNode(commit.message || sha), code);
            }
            list.append(item);
        }
        return list;
    }

    function addHeading(container, text) {
        const heading = document.createElement('p');
        heading.className = 'notes-heading';
        heading.textContent = text;
        container.append(heading);
    }

    // The prompt: release notes or the commit feed, the snooze switch, and
    // the two actions. Everything but the labels comes from Python. The
    // footer is reset to the prompt state, because one window serves every
    // pop-up and may arrive straight from an earlier update.
    window.showUpdatePrompt = (data = {}) => {
        $('update-status').hidden = true;
        $('update-meter-row').hidden = true;
        $('update-close-row').hidden = true;
        $('update-prompt-actions').hidden = false;
        $('update-foot').hidden = false;
        setSwitch($('update-snooze'), false);

        $('update-title').innerHTML = data.title_html || '';
        const intro = $('update-intro');
        intro.innerHTML = data.intro_html || '';
        intro.hidden = !data.intro_html;

        const notes = $('update-notes');
        notes.innerHTML = '';
        if (data.notes_heading) {
            addHeading(notes, data.notes_heading);
            const body = document.createElement('div');
            body.className = 'notes-body';
            body.innerHTML = data.notes_html || '';
            notes.append(body);
        }
        if (data.commits_heading) {
            addHeading(notes, data.commits_heading);
            notes.append(renderCommits(data.commits));
        }

        $('snooze-label').textContent = data.snooze_label || '';
        $('update-snooze-row').hidden = !data.snooze_label;
        $('update-later').textContent = data.later_label || 'Later';
        $('update-now').textContent = data.update_label || 'Update Now';
        $('update-now').focus();
    };

    // The release notes of the installed version: no actions, just the text.
    window.showVersionNotes = (data = {}) => {
        $('update-title').textContent = data.title || '';
        $('update-intro').hidden = true;
        const notes = $('update-notes');
        notes.innerHTML = '';
        const body = document.createElement('div');
        body.className = 'notes-body';
        body.innerHTML = data.html || '';
        notes.append(body);
        $('update-foot').hidden = true;
    };

    // The update starts: the prompt gives way to the progress bar at the
    // bottom of the same window, and Close stays held until it ends. The
    // status line is already filled by Python before this lands.
    window.beginUpdatePhase = () => {
        $('update-status').hidden = false;
        $('update-meter-row').hidden = false;
        window.setUpdateProgress({ percent: 0 });
        $('update-prompt-actions').hidden = true;
        $('update-close-row').hidden = false;
        window.setCloseState({ text: 'Close', enabled: false });
    };

    window.setUpdateStatus = (data = {}) => {
        $('update-status').textContent = data.text || '';
    };

    window.setUpdateProgress = (data = {}) => {
        const percent = Math.max(0, Math.min(100, Number(data.percent) || 0));
        $('update-meter').style.setProperty('--level', `${percent}%`);
        $('update-percent').textContent = `${Math.round(percent)}%`;
    };

    window.setCloseState = (data = {}) => {
        const button = $('update-close');
        button.textContent = data.text || 'Close';
        button.disabled = !data.enabled;
    };

    // Outbound links in the notes open in the user's browser, never in this
    // small window (which would navigate away from the page).
    document.addEventListener('click', (event) => {
        const link = event.target.closest?.('a');
        if (!link) return;
        event.preventDefault();
        const url = link.getAttribute('href');
        if (url && bridge?.openExternalLink) bridge.openExternalLink(url);
    });

    function init() {
        $('update-now').addEventListener('click', () => bridge?.updateNow?.());
        $('update-later').addEventListener('click', () => bridge?.later?.());
        $('update-close').addEventListener('click', () => bridge?.closeClicked?.());
        // The whole snooze row works the switch, like every row of the pixel UI.
        $('update-snooze-row').addEventListener('click', toggleSnooze);

        if (typeof qt === 'undefined' || !qt.webChannelTransport) return;
        new QWebChannel(qt.webChannelTransport, (channel) => {
            bridge = channel.objects?.updates;
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
