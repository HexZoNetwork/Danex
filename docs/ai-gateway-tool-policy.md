# HexAI tool policy

The matrix is the single source of truth for tool scope, approval, and
egress. `tests/test_ai_gateway_policy_matrix.py` fails when this file,
`ai_gateway/tool_policy.json`, or `ai_gateway/app/policy.py` drift apart.

Approval prompts are single-use and bound to the calling user, session,
and the exact call arguments shown in the prompt. Approval is limited to
delete and move operations: direct delete/move tools always ask; `shell`
and `python` ask only when the command or code deletes or moves;
`panel_api` asks only for HTTP DELETE and file delete/rename/move
endpoints. Other writes, edits, and exec calls run directly.
Browser navigation is checked against `AI_BROWSER_ALLOWED_HOSTS` and blocks
loopback, private, link-local, and reserved addresses unless
`AI_BROWSER_ALLOW_PRIVATE=true` is set.

| Tool | Scope | Kind | Approval | Egress |
|---|---|---|---|---|
| `delete_file` | none | write | yes | no |
| `editor_patch` | tenant | write | no | no |
| `editor_preview_edit` | tenant | write | no | no |
| `editor_read` | tenant | read | no | no |
| `editor_replace_selection` | tenant | write | no | no |
| `editor_save` | tenant | write | no | no |
| `editor_selection` | tenant | read | no | no |
| `editor_write` | tenant | write | no | no |
| `file_info` | none | read | no | no |
| `list_files` | none | read | no | no |
| `make_dir` | none | write | no | no |
| `move_file` | none | write | yes | no |
| `panel_api` | tenant | api | delete/move | no |
| `panel_click` | tenant | ui | no | no |
| `panel_file_delete` | tenant | write | yes | no |
| `panel_file_list` | tenant | read | no | no |
| `panel_file_mkdir` | tenant | write | no | no |
| `panel_file_patch` | tenant | write | no | no |
| `panel_file_read` | tenant | read | no | no |
| `panel_file_rename` | tenant | write | yes | no |
| `panel_file_write` | tenant | write | no | no |
| `panel_navigate` | tenant | ui | no | no |
| `panel_read` | tenant | ui | no | no |
| `panel_select` | tenant | ui | no | no |
| `panel_type` | tenant | ui | no | no |
| `panel_wait_for` | tenant | ui | no | no |
| `patch_file` | none | write | no | no |
| `python` | none | exec | delete/move cmds | no |
| `question` | none | ui | no | no |
| `read_file` | none | read | no | no |
| `recall` | none | read | no | no |
| `remember` | none | write | no | no |
| `search_files` | none | read | no | no |
| `server_list` | tenant | read | no | no |
| `server_logs` | tenant | read | no | no |
| `server_scan_files` | tenant | read | no | no |
| `server_security_audit` | tenant | read | no | no |
| `server_status` | tenant | read | no | no |
| `shell` | none | exec | delete/move cmds | no |
| `skill_read` | none | read | no | no |
| `terminal_run` | tenant | exec | no | no |
| `ui_wait` | none | ui | no | no |
| `web_click` | none | egress | no | yes |
| `web_open` | none | egress | no | yes |
| `web_read` | none | egress | no | yes |
| `web_screenshot` | none | egress | no | yes |
| `web_search` | none | egress | no | yes |
| `web_type` | none | egress | no | yes |
| `write_file` | none | write | no | no |
| `zip_create` | none | write | no | no |
| `zip_extract` | none | write | no | no |
