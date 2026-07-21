import copy
from pathlib import Path
from typing import Optional, TypedDict

from tomlkit.toml_document import TOMLDocument

from config import SERVER_LOGGER, paths
from bot.lib.disk_watchers import DirectoryWatcher
from server.utils.misc import dump_toml, load_toml

SERVER_LOGGER = SERVER_LOGGER.bind(tags=["discord_bot"])


class _PermissionException(TypedDict):
    action: "Required[bool]"

    # If all conditions below are met, the value of action is returned
    user: int
    channel: int
    role: list[int]


class _CommandPermission(TypedDict, total=True):
    default: "Required[bool]"  # Default if no relevant _PermissionException
    exceptions: list[_PermissionException]


class _GuildPermissions(TypedDict):
    default: "Required[bool]"  # Default if no relevant _CommandPermission
    commands: dict[str, _CommandPermission]


class PermissionsService:
    perms: dict[int, TOMLDocument]
    default_perms: TOMLDocument

    def __init__(self):
        # Load default perms
        try:
            self.default_perms = self._read_file(
                paths.CONFIG_DIR / "default_perms.toml"
            )
        except Exception:
            SERVER_LOGGER.exception("Unable to load default perms file")
            raise

        # Load guild perms
        self.perms = dict()
        for fp in paths.PERMS_DIR.glob("*.toml"):
            self.load_file(fp, invalidate=True)

        # Watch for perm file edits
        DirectoryWatcher(
            paths.PERMS_DIR, self.load_file, lambda x: x.suffix == ".toml"
        ).start()

    def check(
        self,
        command: str,
        guild: int,
        user: int = -1,
        channel: int = -1,
        roles: Optional[list[int]] = None,
        explicit=False,
    ) -> bool:
        """Check if command is allowed based on permisisons file

        Args:
            command:
            guild: 0 for DMs
            user:
            channel:
            roles:
        """
        roles = roles or []

        # Get guild permissions
        if guild not in self.perms:
            self.register_guild(guild)
        guild_perms: _GuildPermissions = self.perms[guild]  # type: ignore

        # Get command permissions
        command_dct = guild_perms.get("commands")
        if command_dct is None:
            if explicit:
                return False
            return guild_perms["default"]

        command_perms = command_dct.get(command)
        if command_perms is None:
            if explicit:
                return False
            return guild_perms["default"]

        # Check for exceptions
        exceptions = command_perms.get("exceptions")
        if exceptions is None:
            if explicit:
                return False
            return guild_perms["default"]

        for ex in exceptions:
            is_user = user == ex.get("user", user)
            is_channel = channel == ex.get("channel", channel)
            is_role = all(r in roles for r in ex.get("role", []))

            print(user, is_user, channel, is_channel, roles, is_role, ex)
            if is_user and is_channel and is_role:
                return ex["action"]

        # Return command default
        return command_perms["default"]

    def load_file(self, fp: Path, invalidate=True):
        def rename():
            new_fp = fp.parent / (fp.name + ".invalid")
            SERVER_LOGGER.exception(
                f"Invalid perms file. Renaming {fp} to {new_fp.name}"
            )
            fp.replace(new_fp)

        try:
            guild_id = int(fp.stem)
        except Exception:
            rename()
            return

        try:
            perms = self._read_file(fp)
            self.perms[guild_id] = perms
        except Exception:
            if invalidate:
                rename()
                if guild_id in self.perms:
                    SERVER_LOGGER.exception(
                        f"Reverting perms file to previous state: {fp}"
                    )
                    dump_toml(self.perms[guild_id], fp)

    def register_guild(self, id: int) -> None:
        if id not in self.perms:
            guild_perms = copy.deepcopy(self.default_perms)
            self.perms[id] = guild_perms

            fp = paths.PERMS_DIR / f"{id}.toml"
            dump_toml(guild_perms, fp)

    @classmethod
    def _read_file(cls, fp: Path) -> TOMLDocument:
        """Read and validate permissions file"""

        def main():
            data = load_toml(fp)
            validate_guild(data)
            return data

        def validate_guild(data: dict):
            if "default" not in data:
                raise Exception

            if "commands" in data:
                if not isinstance(data["commands"], dict):
                    raise Exception

                for cmd in data["commands"].values():
                    validate_command(cmd)

        def validate_command(data: dict):
            if "default" not in data:
                raise Exception

            if "exceptions" in data:
                if not isinstance(data["exceptions"], list):
                    raise Exception

                for ex in data["exceptions"]:
                    validate_exception(ex)

        def validate_exception(data: dict):
            if "action" not in data:
                raise Exception

        return main()
