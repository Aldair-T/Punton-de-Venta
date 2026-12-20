from unittest.mock import MagicMock, patch

from src.hardware.network import LinuxNetworkController, MockNetworkController

# =========================================
# Tests para MockNetworkController
# =========================================


def test_mock_network_controller_status():
    controller = MockNetworkController(
        current_ssid="Almacen_WiFi",
        current_ip="192.168.1.44",
        connected=True,
    )
    status = controller.get_status()
    assert status.connected is True
    assert status.ssid == "Almacen_WiFi"
    assert status.ip_address == "192.168.1.44"


def test_mock_network_controller_list_networks():
    controller = MockNetworkController()
    networks = controller.list_networks()
    assert len(networks) >= 2
    active_net = next((n for n in networks if n.active), None)
    assert active_net is not None
    assert active_net.ssid == "Almacen_WiFi"


def test_mock_network_controller_connect_success():
    controller = MockNetworkController()
    ok, msg = controller.connect("Red_Nueva", password="secretpassword")
    assert ok is True
    assert "Conectado exitosamente" in msg

    status = controller.get_status()
    assert status.ssid == "Red_Nueva"
    assert status.connected is True


def test_mock_network_controller_connect_error():
    controller = MockNetworkController()
    ok, msg = controller.connect("Almacen_WiFi", password="error")
    assert ok is False
    assert "incorrecta" in msg


# =========================================
# Tests para LinuxNetworkController
# =========================================


@patch("subprocess.run")
def test_linux_network_controller_status(mock_run):
    # Simular llamada device y IP
    mock_run.side_effect = [
        # device list
        MagicMock(returncode=0, stdout="wlan0:wifi:connected:MiRedWiFi\n"),
        # ip list
        MagicMock(returncode=0, stdout="IP4.ADDRESS[1]:192.168.1.50/24\n"),
    ]

    controller = LinuxNetworkController()
    status = controller.get_status()

    assert status.connected is True
    assert status.ssid == "MiRedWiFi"
    assert status.ip_address == "192.168.1.50"


@patch("subprocess.run")
def test_linux_network_controller_list_networks(mock_run):
    mock_run.side_effect = [
        # connection show (saved)
        MagicMock(returncode=0, stdout="MiRedWiFi:802-11-wireless\n"),
        # wifi list
        MagicMock(
            returncode=0,
            stdout="*:MiRedWiFi:90\n :OtraRed:60\n",
        ),
    ]

    controller = LinuxNetworkController()
    networks = controller.list_networks()

    assert len(networks) == 2
    active = [n for n in networks if n.active]
    assert len(active) == 1
    assert active[0].ssid == "MiRedWiFi"


@patch("subprocess.run")
def test_linux_network_controller_connect(mock_run):
    mock_run.return_value = MagicMock(returncode=0, stdout="Device 'wlan0' successfully activated")

    controller = LinuxNetworkController()
    ok, msg = controller.connect("MiRedWiFi", password="password123")

    assert ok is True
    assert "Conectado" in msg
    mock_run.assert_called()
