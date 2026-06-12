import os
import pathlib
import logging
import datetime
import paramiko
from dotenv import load_dotenv
from sampytools.logging_utils import init_logging
from sam_sftp.sftp_init import get_ssh_client,get_initialized_sftp_connection
from sampytools.datetime_utils import to_yyyymmdd
from sam_sftp.sftp_interaction import track_files_in_sftp_directory, remove_files_from_sftp

load_dotenv()

init_logging(level=logging.INFO)

ssh_client=get_ssh_client()
logging.info(f"SSH Client created: {ssh_client}, its type is {type(ssh_client)}")

base_folder=pathlib.Path(os.getenv("BASE_FOLDER"))
creds_folder=base_folder/"creds"
creds_filename="sftp_creds.json"
sftp_conn=get_initialized_sftp_connection(creds_folder/creds_filename)
logging.info(f"SFTP Connection created: {sftp_conn}, its type is {type(sftp_conn)}")

sftp_folder="/cdp/cdp_statestreetgx/uat/outgoing"

adate=datetime.date(2025,10,31)
expected_filenames = [
    f"gpif.{to_yyyymmdd(adate)}_data_exposure.txt",
    f"gpif.{to_yyyymmdd(adate)}_data_obligor.txt",
]

remove_files_from_sftp(sftp_conn,sftp_folder,expected_filenames)

if track_files_in_sftp_directory(sftp_conn, sftp_folder, expected_filenames, timeout_hour=1 / 60, interval_seconds=5):
    logging.info(f"All expected files found in SFTP folder {sftp_folder}")
else:
    logging.error(f"Some expected files are missing in SFTP folder {sftp_folder}")
