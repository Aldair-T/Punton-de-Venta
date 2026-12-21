import subprocess
from unittest.mock import patch

from src.hardware.updater import (
    LinuxAppUpdater,
    MockAppUpdater,
)


def test_mock_app_updater():
    updater = MockAppUpdater()
    assert updater.last_action is None

    res = updater.update()
    assert updater.last_action == "update"
    assert res.ok is True
    assert res.updated is True
    assert "Actualización descargada" in res.message


@patch("subprocess.Popen")
@patch("subprocess.run")
def test_linux_app_updater_success_with_updates(mock_run, mock_popen):
    mock_run.return_value = subprocess.CompletedProcess(
        args=["git", "pull", "--ff-only", "origin", "main"],
        returncode=0,
        stdout=(
            "Updating ab12cd3..ef45gh6\nFast-forward\n "
            "src/main.py | 2 +-\n 1 file changed, 1 insertion(+), 1 deletion(-)\n"
        ),
        stderr="",
    )

    updater = LinuxAppUpdater()
    res = updater.update()

    mock_run.assert_called_once()
    assert mock_run.call_args[0][0] == ["git", "pull", "--ff-only", "origin", "main"]
    assert mock_run.call_args[1]["timeout"] == 20
    assert mock_run.call_args[1]["capture_output"] is True
    assert mock_run.call_args[1]["text"] is True

    # Debe reiniciar el servicio
    mock_popen.assert_called_once_with(["systemctl", "--user", "restart", "pos-almacen.service"])

    assert res.ok is True
    assert res.updated is True
    assert "Actualización descargada" in res.message


@patch("subprocess.Popen")
@patch("subprocess.run")
def test_linux_app_updater_already_up_to_date(mock_run, mock_popen):
    mock_run.return_value = subprocess.CompletedProcess(
        args=["git", "pull", "--ff-only", "origin", "main"],
        returncode=0,
        stdout="Already up to date.\n",
        stderr="",
    )

    updater = LinuxAppUpdater()
    res = updater.update()

    mock_run.assert_called_once()
    # NO debe reiniciar el servicio
    mock_popen.assert_not_called()

    assert res.ok is True
    assert res.updated is False
    assert "El sistema ya está actualizado" in res.message


@patch("subprocess.Popen")
@patch("subprocess.run")
def test_linux_app_updater_git_failure(mock_run, mock_popen):
    mock_run.return_value = subprocess.CompletedProcess(
        args=["git", "pull", "--ff-only", "origin", "main"],
        returncode=1,
        stdout="",
        stderr="fatal: unable to access 'https://github.com/...': Could not resolve host\n",
    )

    updater = LinuxAppUpdater()
    res = updater.update()

    mock_run.assert_called_once()
    mock_popen.assert_not_called()

    assert res.ok is False
    assert res.updated is False
    assert "Error al actualizar el sistema" in res.message


@patch("subprocess.Popen")
@patch("subprocess.run")
def test_linux_app_updater_timeout(mock_run, mock_popen):
    mock_run.side_effect = subprocess.TimeoutExpired(
        cmd=["git", "pull", "--ff-only", "origin", "main"],
        timeout=20,
    )

    updater = LinuxAppUpdater()
    res = updater.update()

    mock_run.assert_called_once()
    mock_popen.assert_not_called()

    assert res.ok is False
    assert res.updated is False
    assert "Tiempo de espera agotado" in res.message


@patch("subprocess.Popen")
@patch("subprocess.run")
def test_linux_app_updater_file_not_found(mock_run, mock_popen):
    mock_run.side_effect = FileNotFoundError("No such file or directory: 'git'")

    updater = LinuxAppUpdater()
    res = updater.update()

    mock_run.assert_called_once()
    mock_popen.assert_not_called()

    assert res.ok is False
    assert res.updated is False
    assert "No se pudo ejecutar git" in res.message
