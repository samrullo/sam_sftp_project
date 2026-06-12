import re
import pathlib
from unittest.mock import MagicMock, patch, call
import pytest
from sampytools.list_utils import get_list_diff

# Import the actual module under test
import sam_sftp.sftp_interaction as sftp_interaction


def test_list_files_in_sftp_directory_calls_listdir():
    mock_sftp = MagicMock()
    mock_sftp.listdir.return_value = ["a.txt", "b.csv"]

    result = sftp_interaction.list_files_in_sftp_directory(mock_sftp, "/some/dir")

    mock_sftp.listdir.assert_called_once_with("/some/dir")
    assert result == ["a.txt", "b.csv"]


def test_check_if_file_exists_in_sftp_with_exact_and_regex():
    mock_sftp = MagicMock()

    # no match
    mock_sftp.listdir.return_value = ["a.txt", "b.txt"]
    assert sftp_interaction.check_if_file_exists_in_sftp_directory(
        mock_sftp, "/d", "target_1.csv"
    ) is False
    assert sftp_interaction.check_if_file_exists_in_sftp_directory(
        mock_sftp, "/d", r"target_\d+\.csv"
    ) is False

    # exact match (string)
    mock_sftp.listdir.return_value = ["target_1.csv", "other.txt"]
    assert sftp_interaction.check_if_file_exists_in_sftp_directory(
        mock_sftp, "/d", "target_1.csv"
    ) is True

    # regex string
    mock_sftp.listdir.return_value = ["target_123.csv", "other.txt"]
    assert sftp_interaction.check_if_file_exists_in_sftp_directory(
        mock_sftp, "/d", r"target_\d+\.csv"
    ) is True

    # compiled pattern
    pat = re.compile(r"target_\d+\.csv")
    assert sftp_interaction.check_if_file_exists_in_sftp_directory(
        mock_sftp, "/d", pat
    ) is True


def test_match_and_locate_files_in_sftp_exact_regex_compiled_and_dedup_preserve_order():
    mock_sftp = MagicMock()
    # note names chosen to test fullmatch vs partial matches and ordering
    mock_sftp.listdir.return_value = [
        "alpha_1.txt",
        "alpha_2.txt",
        "beta_1.csv",
        "alpha_1.txt",  # duplicate to test deduplication result preserves first occurrence
        "gamma.txt.old"  # should not match fullmatch patterns that expect .txt
    ]

    # patterns: exact string, regex string, compiled pattern, and a pattern that would partially match gamma but shouldn't due to fullmatch
    patterns = [
        "alpha_1.txt",                # exact; should add "alpha_1.txt" as-is (first occurrence)
        r"alpha_.*\.txt",             # regex string; should match alpha_1.txt and alpha_2.txt, but alpha_1 already added, alpha_2 appended
        re.compile(r"beta_.*\.csv"),  # compiled pattern; should match beta_1.csv
        r".*\.txt"                    # would match alpha_*.txt and gamma.txt.old only partially; because we use fullmatch, gamma.txt.old does NOT match
    ]

    found = sftp_interaction.match_and_locate_files_in_sftp(mock_sftp, "/d", patterns)
    print(f"Found files: {found}")

    # deduplicated and order-preserving expected result: first alpha_1 from exact, then alpha_2, then beta_1.csv
    assert get_list_diff(found, ["alpha_1.txt", "alpha_2.txt", "beta_1.csv"]) == []


def test_check_if_files_exist_in_sftp_all_true_and_false():
    mock_sftp = MagicMock()

    # Case: not all patterns matched -> False
    mock_sftp.listdir.return_value = ["a.txt", "b_1.csv"]
    patterns = [r"a\.txt", r"b_\d+\.csv", r"missing_\d+\.dat"]
    assert sftp_interaction.check_if_files_exist_in_sftp_directory(mock_sftp, "/d", patterns) is False

    # Case: all patterns matched -> True
    mock_sftp.listdir.return_value = ["a.txt", "b_1.csv", "missing_1.dat"]
    assert sftp_interaction.check_if_files_exist_in_sftp_directory(mock_sftp, "/d", patterns) is True


def test_download_files_from_sftp_calls_get_and_returns_paths(tmp_path):
    mock_sftp = MagicMock()
    local_folder = tmp_path / "downloads"
    local_folder.mkdir()
    sftp_directory = "/remote/dir"
    filenames = ["one.txt", "two.csv"]

    returned_paths = sftp_interaction.download_files_from_sftp(
        mock_sftp, sftp_directory, filenames, local_folder
    )

    # Ensure sftp.get called for each file with remote and local paths
    assert mock_sftp.get.call_count == 2
    mock_sftp.get.assert_any_call(f"{sftp_directory}/one.txt", (local_folder / "one.txt").as_posix())
    mock_sftp.get.assert_any_call(f"{sftp_directory}/two.csv", (local_folder / "two.csv").as_posix())

    # Ensure returned list contains pathlib.Path objects pointing to the files
    assert returned_paths == [local_folder / "one.txt", local_folder / "two.csv"]
    assert all(isinstance(p, pathlib.Path) for p in returned_paths)


@patch("sam_sftp.sftp_interaction.time.sleep", return_value=None)
def test_track_control_file_picked_up_breaks_early_when_found(mock_sleep):
    mock_sftp = MagicMock()

    # Replace check_if_file_exists_in_sftp_directory so first call returns True (found immediately)
    with patch(
        "sam_sftp.sftp_interaction.check_if_file_exists_in_sftp_directory",
        return_value=True,
    ) as mock_tracker:
        # Patch tqdm to provide a context manager with a simple mock object
        fake_tqdm = MagicMock()
        fake_ctx_mgr = MagicMock()
        fake_ctx_mgr.__enter__.return_value = fake_tqdm
        fake_ctx_mgr.__exit__.return_value = None
        with patch("sam_sftp.sftp_interaction.tqdm", return_value=fake_ctx_mgr):
            result = sftp_interaction.track_control_file_picked_up(
                mock_sftp,
                "/d",
                "control.txt",
                control_file_suffix="x",
                timeout_hour=0.001,
                interval_seconds=1,
            )
    # Should have returned True and not sleep many times
    assert result is True
    mock_tracker.assert_called_once()
    # time.sleep should not be called more than once because we broke early (allow 0..1 calls)
    assert mock_sleep.call_count <= 1


@patch("sam_sftp.sftp_interaction.time.sleep", return_value=None)
def test_track_control_file_picked_up_handles_exceptions_and_continues(mock_sleep):
    mock_sftp = MagicMock()

    # Simulate check_if_file_exists_in_sftp_directory raising on first try, then returning False and eventually True.
    side_effects = [Exception("boom"), False, True]

    def side_effect(*args, **kwargs):
        v = side_effects.pop(0)
        if isinstance(v, Exception):
            raise v
        return v

    with patch(
        "sam_sftp.sftp_interaction.check_if_file_exists_in_sftp_directory",
        side_effect=side_effect,
    ) as mock_tracker:
        fake_tqdm = MagicMock()
        fake_ctx_mgr = MagicMock()
        fake_ctx_mgr.__enter__.return_value = fake_tqdm
        fake_ctx_mgr.__exit__.return_value = None
        with patch("sam_sftp.sftp_interaction.tqdm", return_value=fake_ctx_mgr):
            result = sftp_interaction.track_control_file_picked_up(
                mock_sftp,
                "/d",
                "control.txt",
                control_file_suffix="x",
                timeout_hour=0.001,
                interval_seconds=1,
            )
    assert result is True
    # check_if_file_exists_in_sftp_directory should have been called multiple times (at least twice)
    assert mock_tracker.call_count >= 2


@patch("sam_sftp.sftp_interaction.time.sleep", return_value=None)
def test_track_files_based_on_pattern_breaks_when_all_found(mock_sleep):
    mock_sftp = MagicMock()

    # Patch check_if_files_exist_in_sftp_directory to return True immediately
    with patch(
        "sam_sftp.sftp_interaction.check_if_files_exist_in_sftp_directory",
        return_value=True,
    ) as mock_tracker:
        fake_tqdm = MagicMock()
        fake_ctx_mgr = MagicMock()
        fake_ctx_mgr.__enter__.return_value = fake_tqdm
        fake_ctx_mgr.__exit__.return_value = None
        with patch("sam_sftp.sftp_interaction.tqdm", return_value=fake_ctx_mgr):
            result = sftp_interaction.track_files_in_sftp_directory(
                mock_sftp, "/d", ["a.*", "b.*"], timeout_hour=0.001, interval_seconds=1
            )

    assert result is True
    mock_tracker.assert_called_once()


def test_upload_files_to_sftp_success(tmp_path):
    # arrange
    local_folder = tmp_path / "local"
    local_folder.mkdir()
    filenames = ["one.txt", "two.csv"]

    # create the files that will be uploaded
    for fn in filenames:
        (local_folder / fn).write_text(f"contents of {fn}", encoding="utf-8")

    mock_sftp = MagicMock()

    sftp_dir = "/remote/dir"

    # act
    returned_paths = sftp_interaction.upload_files_to_sftp(
        sftp_client=mock_sftp,
        sftp_directory=sftp_dir,
        target_filenames=filenames,
        local_folder=local_folder,
    )

    # assert: put was called for each file with (local_path, remote_path)
    assert mock_sftp.put.call_count == 2
    mock_sftp.put.assert_any_call((local_folder / "one.txt").as_posix(), f"{sftp_dir}/one.txt")
    mock_sftp.put.assert_any_call((local_folder / "two.csv").as_posix(), f"{sftp_dir}/two.csv")

    # returned paths are pathlib.Path objects pointing to the local files
    assert returned_paths == [local_folder / "one.txt", local_folder / "two.csv"]
    assert all(isinstance(p, pathlib.Path) for p in returned_paths)


def test_upload_files_to_sftp_propagates_exception(tmp_path):
    local_folder = tmp_path / "local"
    local_folder.mkdir()
    filenames = ["good.txt", "bad.txt"]

    # create just the first file
    (local_folder / "good.txt").write_text("ok", encoding="utf-8")
    # do not create bad.txt to simulate a possible missing-file situation (or remote error)

    # Make a mock sftp client whose put raises on the second call
    def put_side_effect(local_path, remote_path):
        if local_path.endswith("bad.txt"):
            raise FileNotFoundError("simulated upload error for bad.txt")
        return None

    mock_sftp = MagicMock()
    mock_sftp.put.side_effect = put_side_effect

    sftp_dir = "/remote/dir"

    # Expect the FileNotFoundError to propagate from the function
    with pytest.raises(FileNotFoundError):
        sftp_interaction.upload_files_to_sftp(
            sftp_client=mock_sftp,
            sftp_directory=sftp_dir,
            target_filenames=filenames,
            local_folder=local_folder,
        )

    # verify put was attempted for the first file and then raised on the second
    assert mock_sftp.put.call_count >= 1
    mock_sftp.put.assert_any_call((local_folder / "good.txt").as_posix(), f"{sftp_dir}/good.txt")
    mock_sftp.put.assert_any_call((local_folder / "bad.txt").as_posix(), f"{sftp_dir}/bad.txt")


def test_remove_files_from_sftp_propagates_exception():
    # arrange
    filenames = ["good.txt", "bad.txt"]

    # make a mock sftp client whose remove raises on the second call
    def remove_side_effect(remote_path):
        if remote_path.endswith("bad.txt"):
            raise FileNotFoundError("simulated remove error for bad.txt")
        return None

    mock_sftp = MagicMock()
    mock_sftp.remove.side_effect = remove_side_effect

    sftp_dir = "/remote/dir"

    # Patch check_if_file_exists_in_sftp_directory to report files exist so remove() is attempted
    with patch(
        "sam_sftp.sftp_interaction.check_if_file_exists_in_sftp_directory",
        return_value=True,
    ) as mock_tracker:
        # act / assert: expect the FileNotFoundError to propagate from the function
        with pytest.raises(FileNotFoundError):
            sftp_interaction.remove_files_from_sftp(
                sftp_client=mock_sftp,
                sftp_directory=sftp_dir,
                target_filenames=filenames,
            )

        # verify check_if_file_exists_in_sftp_directory was called for each file
        assert mock_tracker.call_count >= 1

    # verify remove was attempted for the first file and then raised on the second
    assert mock_sftp.remove.call_count >= 1
    mock_sftp.remove.assert_any_call(f"{sftp_dir}/good.txt")
    mock_sftp.remove.assert_any_call(f"{sftp_dir}/bad.txt")


def test_remove_files_from_sftp_calls_remove_for_each_file_when_no_error():
    # arrange
    filenames = ["a.txt", "b.txt", "c.txt"]
    mock_sftp = MagicMock()
    # default remove returns None (no exception)

    sftp_dir = "/remote/dir"

    # Patch check_if_file_exists_in_sftp_directory to report files exist
    with patch(
        "sam_sftp.sftp_interaction.check_if_file_exists_in_sftp_directory",
        return_value=True,
    ):
        # act
        sftp_interaction.remove_files_from_sftp(
            sftp_client=mock_sftp,
            sftp_directory=sftp_dir,
            target_filenames=filenames,
        )

    # assert: remove called for each file
    assert mock_sftp.remove.call_count == len(filenames)
    for name in filenames:
        mock_sftp.remove.assert_any_call(f"{sftp_dir}/{name}")


def test_remove_files_from_sftp_skips_missing_files():
    # arrange
    filenames = ["exists.txt", "missing.txt", "also_exists.txt"]
    mock_sftp = MagicMock()
    sftp_dir = "/remote/dir"

    # Create a side effect for check_if_file_exists_in_sftp_directory so only some files are reported as existing
    def track_side_effect(sftp_client, directory, pattern_or_name):
        # pattern_or_name can be a str or a compiled re.Pattern; normalize to string
        if isinstance(pattern_or_name, re.Pattern):
            patstr = pattern_or_name.pattern
        else:
            patstr = str(pattern_or_name)
        # return True only for names that contain 'exists'
        return "exists" in patstr

    with patch(
        "sam_sftp.sftp_interaction.check_if_file_exists_in_sftp_directory",
        side_effect=track_side_effect,
    ) as mock_tracker:
        sftp_interaction.remove_files_from_sftp(
            sftp_client=mock_sftp,
            sftp_directory=sftp_dir,
            target_filenames=filenames,
        )

    # remove should be called only for files where check_if_file_exists_in_sftp_directory returned True
    mock_sftp.remove.assert_any_call(f"{sftp_dir}/exists.txt")
    mock_sftp.remove.assert_any_call(f"{sftp_dir}/also_exists.txt")

    # ensure missing.txt was not removed by checking recorded calls
    assert call(f"{sftp_dir}/missing.txt") not in mock_sftp.remove.call_args_list

    # check should have been called for each target filename
    assert mock_tracker.call_count == len(filenames)
