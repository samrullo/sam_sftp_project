# tests/test_sftp_init.py
import json
from unittest.mock import MagicMock, patch

import pytest

# import module under test
import sam_sftp.sftp_init as sftp_init


def test_get_sftp_hostname_and_port_from_env_defaults(monkeypatch):
    # Ensure defaults used when env vars not set
    monkeypatch.delenv("SFTP_HOSTNAME", raising=False)
    monkeypatch.delenv("SFTP_PORT", raising=False)

    hostname, port = sftp_init.get_sftp_hostname_and_port_from_env()

    assert hostname == "sftpdata.corporateapps.com"
    assert isinstance(port, int)
    assert port == 22


def test_get_sftp_hostname_and_port_from_env_overrides(monkeypatch):
    monkeypatch.setenv("SFTP_HOSTNAME", "example.host")
    monkeypatch.setenv("SFTP_PORT", "2222")

    hostname, port = sftp_init.get_sftp_hostname_and_port_from_env()

    assert hostname == "example.host"
    assert port == 2222


@patch("sam_sftp.sftp_init.read_json_file")
def test_get_sftp_username_and_password_reads_json(mock_read_json_file, tmp_path):
    # Setup fake JSON content returned by read_json_file
    mock_read_json_file.return_value = {"username": "user1", "password": "pass1"}

    creds_path = tmp_path / "creds.json"
    # The function uses read_json_file, so the actual file content isn't required.
    creds_path.write_text(json.dumps({"username": "user1", "password": "pass1"}), encoding="utf-8")

    creds = sftp_init.get_sftp_username_and_password(creds_path)

    assert creds.username == "user1"
    assert creds.password == "pass1"
    mock_read_json_file.assert_called_once_with(creds_path, encoding="utf-8")


@patch("sam_sftp.sftp_init.paramiko.SSHClient")
def test_get_ssh_client_sets_missing_host_key_policy(mock_sshclient_class):
    # Make the SSHClient constructor return a MagicMock instance
    mock_client = MagicMock()
    mock_sshclient_class.return_value = mock_client

    client = sftp_init.get_ssh_client()

    # Should have returned the mock client
    assert client is mock_client
    # Ensure the policy setter was called
    mock_client.set_missing_host_key_policy.assert_called_once()
    # It should be called with something (AutoAddPolicy instance)
    args, _ = mock_client.set_missing_host_key_policy.call_args
    assert len(args) == 1


def test_get_connected_ssh_client_calls_connect():
    mock_ssh_client = MagicMock()
    creds = sftp_init.SFTPCreds(username="u", password="p")
    hostname = "host.test"
    port = 2200

    returned = sftp_init.get_connected_ssh_client(mock_ssh_client, creds, hostname, port)

    # Ensure connect was called with the expected arguments
    mock_ssh_client.connect.assert_called_once_with(hostname=hostname, port=port, username="u", password="p")
    # Should return the same ssh_client
    assert returned is mock_ssh_client


def test_get_sftp_connection_opens_sftp():
    mock_ssh_client = MagicMock()
    mock_sftp = MagicMock()
    mock_ssh_client.open_sftp.return_value = mock_sftp

    sftp = sftp_init.get_sftp_connection(mock_ssh_client)

    mock_ssh_client.open_sftp.assert_called_once()
    assert sftp is mock_sftp


@patch("sam_sftp.sftp_init.get_sftp_hostname_and_port_from_env")
@patch("sam_sftp.sftp_init.get_sftp_username_and_password")
@patch("sam_sftp.sftp_init.get_ssh_client")
@patch("sam_sftp.sftp_init.get_connected_ssh_client")
@patch("sam_sftp.sftp_init.get_sftp_connection")
def test_get_initialized_sftp_connection_integration(
    mock_get_sftp_connection,
    mock_get_connected_ssh_client,
    mock_get_ssh_client,
    mock_get_username_and_password,
    mock_get_hostname_and_port,
    tmp_path
):
    # Arrange mocks
    mock_get_hostname_and_port.return_value = ("host.integration", 2022)
    creds = sftp_init.SFTPCreds(username="integration_user", password="integration_pass")
    mock_get_username_and_password.return_value = creds

    mock_ssh_client = MagicMock()
    mock_get_ssh_client.return_value = mock_ssh_client
    mock_get_connected_ssh_client.return_value = mock_ssh_client

    mock_sftp_conn = MagicMock()
    mock_get_sftp_connection.return_value = mock_sftp_conn

    # Provide a creds file path (the patched get_sftp_username_and_password will be used instead)
    fake_creds_path = tmp_path / "creds.json"
    fake_creds_path.write_text("{}", encoding="utf-8")

    # Act
    sftp_conn = sftp_init.get_initialized_sftp_connection(fake_creds_path)

    # Assert integration flow
    mock_get_hostname_and_port.assert_called_once()
    mock_get_username_and_password.assert_called_once_with(fake_creds_path)
    mock_get_ssh_client.assert_called_once()
    mock_get_connected_ssh_client.assert_called_once_with(mock_ssh_client, creds, "host.integration", 2022)
    mock_get_sftp_connection.assert_called_once_with(mock_ssh_client)
    assert sftp_conn is mock_sftp_conn
