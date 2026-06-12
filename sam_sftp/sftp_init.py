import os
import pathlib
import paramiko
from collections import namedtuple
from sampytools.json_utils import read_json_file


def get_sftp_hostname_and_port_from_env(sftp_hostname: str = None, sftp_port: int = None):
    """
    Return sftp hostname and port either from arguments or from environment variables
    :param sftp_hostname:
    :param sftp_port:
    :return:
    """
    if sftp_hostname is None:
        sftp_hostname = os.getenv("SFTP_HOSTNAME", "sftpdata.corporateapps.com")
    if sftp_port is None:
        sftp_port = int(os.getenv("SFTP_PORT", "22"))  # Default to port 22 if not set
    return sftp_hostname, sftp_port


SFTPCreds = namedtuple("Creds", ["username", "password"])


def get_sftp_username_and_password(creds_file: pathlib.Path):
    sftp_creds = read_json_file(creds_file, encoding="utf-8")
    username = sftp_creds["username"]
    password = sftp_creds["password"]
    return SFTPCreds(username=username, password=password)


def get_ssh_client() -> paramiko.SSHClient:
    ssh_client = paramiko.SSHClient()
    ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    return ssh_client


def get_connected_ssh_client(ssh_client: paramiko.SSHClient, sftp_creds: SFTPCreds,
                             sftp_hostname: str, sftp_port: int) -> paramiko.SSHClient:
    ssh_client.connect(hostname=sftp_hostname, port=sftp_port,
                       username=sftp_creds.username, password=sftp_creds.password)
    return ssh_client


def get_sftp_connection(ssh_client: paramiko.SSHClient) -> paramiko.SFTPClient:
    return ssh_client.open_sftp()


def get_initialized_sftp_connection(creds_file: pathlib.Path,
                                    sftp_hostname: str = None,
                                    sftp_port: int = None) -> paramiko.SFTPClient:
    """
    Initialize and return an SFTP connection
    :param creds_file:
    :param sftp_hostname:
    :param sftp_port:
    :return:
    """
    sftp_hostname, sftp_port = get_sftp_hostname_and_port_from_env(sftp_hostname, sftp_port)
    sftp_creds = get_sftp_username_and_password(creds_file)
    ssh_client = get_ssh_client()
    connected_ssh_client = get_connected_ssh_client(ssh_client, sftp_creds,
                                                    sftp_hostname, sftp_port)
    sftp_connection = get_sftp_connection(connected_ssh_client)
    return sftp_connection
