import logging
import pathlib
import paramiko
from sampytools.list_utils import flatten_list_of_lists
from tqdm import tqdm
import time
import re
from typing import Union, Iterable, List

PatternOrStr = Union[str, re.Pattern]


def list_files_in_sftp_directory(sftp_client: paramiko.SFTPClient, sftp_directory: str) -> list[str]:
    return sftp_client.listdir(sftp_directory)


def check_if_file_exists_in_sftp_directory(
        sftp_client: paramiko.SFTPClient,
        sftp_directory: str,
        target_filename_pattern: Union[str, re.Pattern]
) -> bool:
    """
    Check whether a file exists in the SFTP directory by:
      - exact match if a string is provided
      - regex match if a compiled regex is provided
      - if a regex string is provided, compile it

    :param sftp_client: Active Paramiko SFTPClient object
    :param sftp_directory: Path to directory on SFTP server
    :param target_filename_pattern: Exact filename, regex string, or compiled regex pattern
    :return: True if a matching file is found, False otherwise
    """

    # Get filenames in directory
    sftp_files = list_files_in_sftp_directory(sftp_client, sftp_directory)

    # Case 1: Pattern is a compiled regex
    if isinstance(target_filename_pattern, re.Pattern):
        pattern = target_filename_pattern
        return any(pattern.fullmatch(file) for file in sftp_files)

    # Case 2: Pattern is a plain string
    # First try exact match
    if target_filename_pattern in sftp_files:
        return True

    # Otherwise treat the string as regex
    try:
        pattern = re.compile(target_filename_pattern)
    except re.error:
        # If invalid regex, escape and match literally
        pattern = re.compile(re.escape(target_filename_pattern))

    return any(pattern.fullmatch(file) for file in sftp_files)


def match_and_locate_files_in_sftp(
        sftp_client: paramiko.SFTPClient,
        sftp_directory: str,
        target_filename_patterns: Iterable[PatternOrStr],
) -> List[str]:
    """
    Locate files matching the provided patterns in the specified SFTP directory.

    Behavior:
    - Each pattern can be:
      * a `str` -> first treated as an exact filename (first occurrence in sftp_files);
                   if not present, treated as a regex string
      * a compiled `re.Pattern` -> applied directly
    - Regex checks use `fullmatch()` so the entire filename must match the pattern
    - Returns a deduplicated list of matched filenames preserving discovery order.
    """
    sftp_files = list_files_in_sftp_directory(sftp_client, sftp_directory)

    matched: List[str] = []
    seen: set[str] = set()

    for pat in target_filename_patterns:
        # If compiled regex is provided, use it directly and iterate sftp_files in order
        if isinstance(pat, re.Pattern):
            pattern = pat
            for fname in sftp_files:
                if fname not in seen and pattern.fullmatch(fname):
                    seen.add(fname)
                    matched.append(fname)
            continue

        # pat is a string: try to find an exact filename (first occurrence)
        exact_found = None
        for fname in sftp_files:
            if fname == pat:
                exact_found = fname
                break

        if exact_found:
            if exact_found not in seen:
                seen.add(exact_found)
                matched.append(exact_found)
            # exact match handled; continue to next pattern
            continue

        # treat string as regex: compile, fallback to escaped literal on error
        try:
            pattern = re.compile(pat)
        except re.error:
            pattern = re.compile(re.escape(pat))

        for fname in sftp_files:
            if fname not in seen and pattern.fullmatch(fname):
                seen.add(fname)
                matched.append(fname)

    return matched


def check_if_files_exist_in_sftp_directory(
        sftp_client: paramiko.SFTPClient,
        sftp_directory: str,
        target_filename_patterns: Iterable[PatternOrStr]
) -> bool:
    """
    Return True if for every pattern in target_filename_patterns there exists at least one
    filename in the SFTP directory that matches it.

    Each pattern may be:
      - a str -> checked first as an exact filename; if not found, treated as a regex string
      - a compiled re.Pattern -> used directly (fullmatch)

    :param sftp_client: active Paramiko SFTPClient
    :param sftp_directory: path on remote SFTP
    :param target_filename_patterns: iterable of str or compiled re.Pattern
    :return: True if every supplied pattern has at least one matching filename, False otherwise
    """
    sftp_files = list_files_in_sftp_directory(sftp_client, sftp_directory)

    for pat in target_filename_patterns:
        # If a compiled regex is provided, use it directly
        if isinstance(pat, re.Pattern):
            pattern = pat
            matched = any(pattern.fullmatch(fname) for fname in sftp_files)
            if not matched:
                return False
            continue

        # At this point pat is expected to be a string
        if pat in sftp_files:
            # exact filename present
            continue

        # try compiling the string as a regex, fallback to escaped literal if invalid
        try:
            pattern = re.compile(pat)
        except re.error:
            pattern = re.compile(re.escape(pat))

        if not any(pattern.fullmatch(fname) for fname in sftp_files):
            return False

    return True


def download_files_from_sftp(sftp_client: paramiko.SFTPClient,
                             sftp_directory: str,
                             target_filenames: list[str],
                             local_folder: pathlib.Path) -> list[pathlib.Path]:
    """
    Download specified files from the SFTP directory to the local folder
    :param sftp_client:
    :param sftp_directory:
    :param target_filenames:
    :param local_folder:
    :return:
    """
    local_filepaths = []
    for remote_filename in target_filenames:
        local_filepath = local_folder / remote_filename
        sftp_client.get(f"{sftp_directory}/{remote_filename}", local_filepath.as_posix())
        logging.info(f"Downloaded {remote_filename} to {local_filepath}")
        local_filepaths.append(local_filepath)
    return local_filepaths


def upload_files_to_sftp(sftp_client: paramiko.SFTPClient,
                         sftp_directory: str,
                         target_filenames: list[str],
                         local_folder: pathlib.Path) -> list[pathlib.Path]:
    """
    Upload specified files from the local folder to the SFTP directory
    :param sftp_client:
    :param sftp_directory:
    :param target_filenames:
    :param local_folder:
    :return:
    """
    local_filepaths = []
    for remote_filename in target_filenames:
        local_filepath = local_folder / remote_filename
        sftp_client.put(local_filepath.as_posix(), f"{sftp_directory}/{remote_filename}")
        logging.info(f"Uploaded {local_filepath} to {remote_filename}")
        local_filepaths.append(local_filepath)
    return local_filepaths


def remove_files_from_sftp(sftp_client: paramiko.SFTPClient,
                           sftp_directory: str,
                           target_filenames: list[str]) -> None:
    """
    Remove specified files from the SFTP directory
    :param sftp_client:
    :param sftp_directory:
    :param target_filenames:
    :return:
    """
    for remote_filename in target_filenames:
        if check_if_file_exists_in_sftp_directory(sftp_client, sftp_directory, remote_filename):
            sftp_client.remove(f"{sftp_directory}/{remote_filename}")
            logging.info(f"Removed {remote_filename} from {sftp_directory}")
        else:
            logging.info(f"{remote_filename} does not exist in {sftp_directory}, skipping removal")


def track_control_file_picked_up(
    sftp_client: paramiko.SFTPClient,
    sftp_directory: str,
    control_filename: str,
    control_file_suffix: str = "x",
    timeout_hour: float = 0.5,
    interval_seconds: int = 15,
) -> bool:
    """
    Track if the control file (control_filename + control_file_suffix) is present within the timeout period.

    Returns:
      - True  => helper reported the control file exists (success)
      - False => timeout reached without the helper reporting the file exists
    """
    iterations = max(1, int(timeout_hour * 3600 // interval_seconds))

    # build a safe regex that matches the literal control filename+suffix
    pattern = re.compile(rf"{re.escape(control_filename)}{re.escape(control_file_suffix)}")

    with tqdm(total=iterations, desc=f"Waiting for {control_filename} to be picked up") as pbar:
        found = False
        for i in range(iterations):
            try:
                # If the helper reports the file exists => success
                exists = check_if_file_exists_in_sftp_directory(sftp_client, sftp_directory, pattern)
                if exists:
                    found = True
                    logging.info(
                        f"{control_filename} detected in {sftp_directory} (after {i * interval_seconds} seconds)."
                    )
                    break
                else:
                    pbar.set_description(f"Time passed {i * interval_seconds} seconds to track {control_filename}")
            except Exception as e:
                logging.error(f"Error while checking for {control_filename} in {sftp_directory}: {e}")

            pbar.update(1)
            time.sleep(interval_seconds)

    if not found:
        logging.warning(f"Timeout reached. {control_filename} was not detected in {sftp_directory} within {timeout_hour} hours.")
        return False

    return True


def track_files_in_sftp_directory(
        sftp_client: paramiko.SFTPClient,
        sftp_directory: str,
        filename_patterns: Iterable[PatternOrStr],
        timeout_hour: float = 1.0,
        interval_seconds: int = 60,
) -> bool:
    """
    Track if all files matching the filename_patterns exist in the specified SFTP directory within the timeout period
    :param sftp_client:
    :param sftp_directory:
    :param filename_patterns:
    :param timeout_hour:
    :param interval_seconds:
    :return: whether all files are found within the timeout period
    """
    # Pre-compile strings into regex patterns once
    compiled_patterns = [
        p if isinstance(p, re.Pattern) else re.compile(rf"{p}")
        for p in filename_patterns
    ]

    iterations = int(timeout_hour * 3600 // interval_seconds)

    with tqdm(total=iterations, desc="Waiting for files to arrive") as pbar:
        for i in range(iterations):
            try:
                # Check using your helper
                all_found = check_if_files_exist_in_sftp_directory(
                    sftp_client,
                    sftp_directory,
                    compiled_patterns
                )

                if all_found:
                    logging.info("All files detected.")
                    return True
                else:
                    pbar.set_description(f"Time passed {i * interval_seconds} seconds to track files")

            except Exception as e:
                logging.error(f"Error while tracking files in {sftp_directory}: {e}")

            pbar.update(1)
            time.sleep(interval_seconds)

    logging.warning(f"Timeout reached. Not all files matching patterns were found in {sftp_directory}.")
    return False
