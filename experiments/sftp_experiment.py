import os
import pathlib
import logging
import paramiko
from dotenv import load_dotenv
from sampytools.logging_utils import init_logging
from sam_sftp.sftp_init import get_ssh_client,get_initialized_sftp_connection

load_dotenv()

init_logging(level=logging.INFO)

ssh_client=get_ssh_client()
logging.info(f"SSH Client created: {ssh_client}, its type is {type(ssh_client)}")

base_folder=pathlib.Path(os.getenv("BASE_FOLDER"))
creds_folder=base_folder/"creds"
creds_filename="sftp_creds.json"
sftp_conn=get_initialized_sftp_connection(creds_folder/creds_filename)
logging.info(f"SFTP Connection created: {sftp_conn}, its type is {type(sftp_conn)}")