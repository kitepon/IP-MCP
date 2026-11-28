"""Print the MCP_OAUTH_MASTER_PASSWORD_HASH value for a password read from stdin, not argv."""
import sys

from ip_mcp.auth.provider import hash_password

password = sys.stdin.read().rstrip("\n")
if not password:
    sys.exit("ERROR: give the password on stdin")
print(hash_password(password))
