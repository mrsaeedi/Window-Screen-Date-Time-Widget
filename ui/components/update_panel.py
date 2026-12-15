"""On-demand GitHub updates for the Windows widget."""

import hashlib
from pathlib import Path

from PyQt6.QtCore import QIODevice, QSaveFile, QTemporaryDir, QTimer, QUrl
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget

from config.translations import TRANSLATIONS
from config.version import APP_VERSION
from core.app_update import (
    INSTALLER_NAME, LATEST_RELEASE_URL, MissingInstaller, Release,
    can_install_update, launch_silent_install, parse_latest_release,
)


_DOWNLOAD_HOSTS = {'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}


class UpdatePanel(QWidget):
    def __init__(self, lang: str, parent):
        super().__init__(parent)
        self._labels = TRANSLATIONS[lang]
        self._network = QNetworkAccessManager(self)
        self._reply = None
        self._directory = None
        self._file = None
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.setInterval(30000)
        self._timeout.timeout.connect(self._cancel_request)
        parent.finished.connect(self.cancel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(QLabel(self._labels['update_current'].format(version=APP_VERSION)), 1)
        self._button = QPushButton(self._labels['update'])
        self._button.setAutoDefault(False)
        self._button.clicked.connect(self.check)
        row.addWidget(self._button)
        layout.addLayout(row)
        self._status = QLabel()
        self._status.setWordWrap(True)
        self._status.hide()
        layout.addWidget(self._status)
        self._progress = QProgressBar()
        self._progress.hide()
        layout.addWidget(self._progress)

    def _show_status(self, key: str) -> None:
        self._status.setText(self._labels[key])
        self._status.show()

    def check(self) -> None:
        if self._reply is not None:
            return
        self._button.setText(self._labels['update'])
        self._show_status('update_checking')
        self._request(LATEST_RELEASE_URL, {'api.github.com'}, self._on_checked)

    def _request(self, url: str, redirect_hosts: set, callback) -> QNetworkReply:
        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b'User-Agent', f'ScreenTimeWidget/{APP_VERSION}'.encode('ascii'))
        accept = b'application/vnd.github+json' if url == LATEST_RELEASE_URL else b'application/octet-stream'
        request.setRawHeader(b'Accept', accept)
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.UserVerifiedRedirectPolicy,
        )
        self._button.setEnabled(False)
        reply = self._network.get(request)
        self._reply = reply
        self._timeout.start()

        def verify_redirect(target):
            target = reply.url().resolved(target)
            if target.scheme() == 'https' and target.host() in redirect_hosts and target.port(443) == 443:
                reply.redirectAllowed.emit()
            else:
                reply.abort()

        reply.redirected.connect(verify_redirect)
        reply.downloadProgress.connect(lambda _received, _total: self._timeout.start())
        reply.finished.connect(lambda: self._request_finished(reply, callback))
        return reply

    def _request_finished(self, reply: QNetworkReply, callback) -> None:
        if reply is self._reply:
            self._reply = None
            self._timeout.stop()
            self._button.setEnabled(True)
            callback(reply)
        reply.deleteLater()

    def _cancel_request(self) -> None:
        if self._reply is not None:
            self._reply.abort()

    def cancel(self) -> None:
        reply = self._reply
        self._reply = None
        self._timeout.stop()
        if reply is not None:
            reply.abort()
        self._discard_download()

    def _on_checked(self, reply: QNetworkReply) -> None:
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self._show_status('update_check_error')
            return
        try:
            release = parse_latest_release(bytes(reply.readAll()))
        except MissingInstaller:
            self._show_status('update_missing_installer')
            return
        except (ValueError, KeyError, TypeError):
            self._show_status('update_check_error')
            return

        if release is None:
            self._status.hide()
            self._button.setText(self._labels['update_latest'])
            return
        if not can_install_update():
            self._show_status('update_installed_only')
            return

        self._status.setText(self._labels['update_available'].format(version=release.version))
        answer = QMessageBox.question(
            self, self._labels['update'],
            self._labels['update_confirm'].format(version=release.version),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._download(release)

    def _download(self, release: Release) -> None:
        self._directory = QTemporaryDir()
        if not self._directory.isValid():
            self._discard_download()
            self._show_status('update_download_error')
            return
        installer = Path(self._directory.path()) / INSTALLER_NAME
        self._file = QSaveFile(str(installer))
        if not self._file.open(QIODevice.OpenModeFlag.WriteOnly):
            self._discard_download()
            self._show_status('update_download_error')
            return

        checksum = hashlib.sha256()
        received = 0
        write_ok = True
        self._show_status('update_downloading')
        self._progress.setValue(0)
        self._progress.show()

        def read_chunk():
            nonlocal received, write_ok
            if self._file is None:
                return
            data = bytes(reply.readAll())
            received += len(data)
            write_ok = received <= release.size and self._file.write(data) == len(data)
            if not write_ok:
                if reply.isRunning():
                    reply.abort()
                return
            checksum.update(data)
            self._progress.setValue(received * 100 // release.size)

        def finish_download(result: QNetworkReply):
            self._progress.hide()
            if result.error() != QNetworkReply.NetworkError.NoError or not write_ok:
                self._discard_download()
                self._show_status('update_download_error')
                return
            if result.bytesAvailable():
                read_chunk()
            if not write_ok or received != release.size or checksum.hexdigest() != release.sha256:
                self._discard_download()
                self._show_status('update_invalid_installer')
                return
            if not self._file.commit():
                self._discard_download()
                self._show_status('update_download_error')
                return
            self._file = None
            self._install(installer, release)

        reply = self._request(release.url, _DOWNLOAD_HOSTS, finish_download)
        reply.readyRead.connect(read_chunk)

    def _discard_download(self) -> None:
        self._file = None
        self._directory = None

    def _install(self, installer: Path, release: Release) -> None:
        try:
            launch_silent_install(installer, release, self._labels)
        except OSError:
            self._discard_download()
            self._show_status('update_install_error')
            return

        self._directory.setAutoRemove(False)
        QApplication.instance().quit()
