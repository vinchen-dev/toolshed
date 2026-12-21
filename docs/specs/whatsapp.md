# WhatsApp: read a chat and search messages from WhatsApp Desktop's own database

Status: draft, written on 2026-12-18. Triage: needs-review. Vince approved four choices on 2026-12-18:
- the messages come from WhatsApp Desktop's local database, with no export;
- the first version reads one chat and searches messages (listing chats and scheduled alerts were offered and not chosen);
- the tools sit in a new `whatsapp` feature, off by default;
- this spec comes before any code.

He confirmed three more the same day: the tools are named `whatsapp-chat` and `whatsapp-search`; status updates and broadcast lists are left out; and the feature ships without a skill. The spec now waits on his review. No issue tracker is configured for this repo, so this file is the spec. Words in this spec (owner, feature, starter set, switched off) are defined in `GLOSSARY.md`; this spec adds push name.

## Problem Statement

The shed can't reach Vince's WhatsApp conversations. To have an agent look at what someone said on WhatsApp, Vince opens WhatsApp, finds the chat, scrolls and copies the text by hand. The other way is to export the chat from his phone: one `.txt` or `.zip` per chat, made by hand every time, and already out of date when it lands. Lark has a dozen shed tools and WhatsApp has none.

WhatsApp has no way to read a personal account from code. Its Business Platform serves business numbers only. The unofficial route, linking a fake WhatsApp Web device through a library such as whatsmeow, breaks WhatsApp's terms and can get the account banned.

The Mac already holds the messages. WhatsApp Desktop, the native App Store app at `/Applications/WhatsApp.app`, keeps every chat it has synced in an unencrypted SQLite database, `ChatStorage.sqlite`, under `~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared/`. On 2026-12-18 it opened read-only from the terminal, with no macOS prompt. It held 16 chats and 7,780 messages, from 2025-05-25 (the day Desktop was linked) to 13:19 that day, minutes before the check.

## Solution

Two read-only tools in a new feature, `whatsapp`, which is off by default:

- **`whatsapp-chat`** returns one chat's messages, oldest first: the newest 50 by default, or those in a time window. The chat is named by part of a person's or group's name.
- **`whatsapp-search`** finds the messages whose text contains a phrase, across every chat or in one chat, newest first. Each match carries its chat, sender and time.

Both tools read WhatsApp Desktop's database where it sits, opened read-only, while WhatsApp keeps running. They never write to it, copy it, send anything or mark anything read. They keep nothing on disk: the messages go only to the caller (stdout or MCP). Results show people and groups by name and never show a phone number. Times are Manila time, like every other shed tool.

Setup is `shed features on whatsapp` then `shed update`, which registers `tool-shed-whatsapp`. There is no sign-in, credential or export. The tools need WhatsApp Desktop installed and linked to the phone. They see only what Desktop has synced, so messages from before it was linked are out of reach (see Out of Scope).

## User Stories

1. As the owner, I want an agent to read a WhatsApp chat by the person's or group's name, so that I can ask about a conversation without copying it out.
2. As the owner, I want part of the name to be enough, with case ignored, so that "juan" finds "Juan Dela Cruz".
3. As the owner, I want a name that fits several chats to be refused with those chats listed, so that I can say which one I meant.
4. As the owner, I want a name that fits no chat to be refused with my most recent chats listed, so that I can find the right name without a separate tool.
5. As the owner, I want the newest 50 messages by default, oldest first, so that the result reads like the chat.
6. As the owner, I want to ask for more or fewer messages, so that a long thread or a quick glance both work.
7. As the owner, I want to limit a read to a time window in Manila time, so that I can see what was said on one day.
8. As the owner, I want to be told when older messages exist beyond what was returned, so that I know the read is not the whole chat.
9. As the owner, I want each sender named as in my contacts, else by their push name marked with "~" as WhatsApp does, and my own messages as "me", so that I can tell who said what.
10. As the owner, I want a photo, video, voice note, document, sticker, GIF, location or link shown as that kind with its caption, so that I know what was sent even though the file is not read.
11. As the owner, I want group notices marked as system, so that a join or a name change is not taken for something someone said.
12. As the owner, I want a message of a kind the tools do not know shown as "other" with its type code, so that nothing is silently dropped.
13. As the owner, I want to search all my chats for a phrase, so that I can find a message when I do not remember the chat.
14. As the owner, I want the search to ignore case, including in non-English letters such as ñ, so that I do not have to remember how it was typed.
15. As the owner, I want to narrow a search to one chat and to a time window, so that a common word still gives a short list.
16. As the owner, I want a search to say how many messages matched in all, so that I know when the list was cut.
17. As the owner, I want no phone number in any result or error, so that a result pasted elsewhere does not spread my contacts' numbers.
18. As the owner, I want the tools never to change WhatsApp, with no read receipts, no sending and no writes, so that reading a chat is invisible to the people in it.
19. As the owner, I want the tools to work while WhatsApp is open, so that I never have to quit it first.
20. As the owner, I want the newest messages included, even the ones WhatsApp has not yet folded into its main file, so that a read is up to the minute.
21. As the owner, I want a clear error when WhatsApp Desktop's database is not there, saying to install and link the app, so that I know what to fix.
22. As the owner, I want a clear error when macOS refuses access, naming the setting that grants it, so that I know what to change.
23. As the owner, I want a clear error when a WhatsApp update has changed the database, instead of wrong or empty results, so that I know the tools need updating.
24. As the owner, I want status updates and broadcast lists left out, so that a read or search covers my conversations only.
25. As the owner, I want the feature off by default, so that a machine without WhatsApp, or one I do not want it on, never offers the tools.
26. As the owner, I want `shed features on whatsapp` and `shed update` to be all the setup, so that nothing needs editing by hand.
27. As an agent, I want `--json` output with a stable shape, so that I can parse messages without reading terminal text.
28. As an agent, I want the tools over MCP with the same inputs as the CLI, so that I can call them from a Claude Code session.
29. As an agent, I want to be told never to schedule these tools, so that other people's messages are never written into run records on disk.
30. As the owner, I want the README, AGENTS.md, the glossary and the design record to describe the feature, so that the docs match what it does.

## Implementation Decisions

### The feature

- `tools/whatsapp/feature.toml`: title "WhatsApp", description "Read and search your WhatsApp chats from WhatsApp Desktop's database on this Mac", `starter = false`, `needs = []`.
- Two tools, `whatsapp-chat` and `whatsapp-search`, each at version 0.1.0.
- The database reader is one module kept in `whatsapp-chat`'s folder. `whatsapp-search` loads it through the registry's loaders, the way `product-search` loads `browser-fetch`. Both tools are in one feature, so `tests/test_tree.py`'s rule on loading allows it.
- It uses only the standard library's `sqlite3` and adds no dependency.

### Where the messages come from

- The folder is `~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared/`. `SHED_WHATSAPP_DIR` overrides it, so tests point at a temp folder. Two files in it are read:
  - `ChatStorage.sqlite`: chats, messages, group members and media;
  - `ContactsV2.sqlite`: the names in the owner's address book.
- Each file is opened read-only by URI (`mode=ro`), then read and closed within the run. It is never copied or written, and nothing is cached between runs.
- WhatsApp writes in WAL mode. A read-only reader sees every committed message, including those still in the `-wal` file. On 2026-12-18 the main file was last written at 11:14 and the `-wal` file at 13:19, and the newest message (13:19:53) came from the `-wal` file. A copy of the main file alone would have missed it.
- Before reading, the reader checks that every table and column it uses exists. A missing one fails the run with a `ToolError`: "WhatsApp Desktop's database has changed: <table>.<column> is gone. The whatsapp tools need updating."
- A missing folder or file fails with: "WhatsApp Desktop's database is not at <path>. Install WhatsApp from the App Store, link it to your phone, and run again."
- A file that exists but will not open (macOS refusing access, or file permissions) fails with: "macOS refused to open WhatsApp's database (<sqlite error>). In System Settings → Privacy & Security, allow the app running the shed (your terminal, or Claude Code) to access data from other apps, or give it Full Disk Access, then run again."

### What the tables hold (read on 2026-12-18)

Read-only, counts and column names only. No message text was read for this spec.

- **`ZWACHATSESSION`**, one row per chat:
  - `ZSESSIONTYPE` 0 is a 1:1 chat (11 here, with a JID ending `@s.whatsapp.net` or `@lid`), 1 a group (3, `@g.us`), 2 a broadcast list (1, hidden), and 3 status updates (1, `@status`);
  - `ZPARTNERNAME` is the chat's name, filled for every 1:1 chat and group;
  - `ZARCHIVED`, `ZHIDDEN` and `ZREMOVED` are flags; one 1:1 chat is archived and none is removed.
- **`ZWAMESSAGE`**, one row per message:
  - `ZCHATSESSION` points to the chat;
  - `ZISFROMME` marks the owner's own messages;
  - `ZMESSAGEDATE` is seconds since 2001-01-01 UTC, Apple's reference date. Adding 978,307,200 gives Unix time, which put the newest message at 13:19:53 Manila, the moment the `-wal` file was last written;
  - `ZTEXT` is the text;
  - `ZMESSAGETYPE` is the kind (below);
  - `ZGROUPMEMBER` points to the sender in a group;
  - `ZPUSHNAME` is the sender's push name, filled on all 7,084 group messages from others;
  - `ZMEDIAITEM` points to the media.
- **`ZWAGROUPMEMBER`**: `ZMEMBERJID` is the member's JID, mostly `@lid` (203 of 231). `ZCONTACTNAME` is never filled here.
- **`ZWAMEDIAITEM`**: `ZTITLE` holds an image's caption (179 of 1,762 images have one) and a link's preview title. `ZMEDIALOCALPATH`, `ZLATITUDE` and `ZLONGITUDE` are also here.
- **`ContactsV2.sqlite` › `ZWAADDRESSBOOKCONTACT`**: `ZFULLNAME`, `ZLID` and `ZWHATSAPPID`, for 29 contacts. They name the sender of 1,062 of the 7,084 group messages from others.

### Names

- A chat is named by `ZPARTNERNAME`, and by "Unnamed chat" if that is ever empty.
- A message from the owner says "me" with `from_me` true. In a 1:1 chat the other side's messages carry the chat's name.
- In a group, the sender is:
  1. the address-book name (`ZFULLNAME` where `ZLID` or `ZWHATSAPPID` equals the member's JID);
  2. else the message's push name with a leading "~", as WhatsApp shows someone who is not in the owner's contacts;
  3. else "someone".
- No phone number or JID appears in a result or an error message.

### Message kinds

`ZMESSAGETYPE` maps to a `kind`:

| Code | Kind | Evidence on 2026-12-18 |
|---|---|---|
| 0 | text | 5,589 messages, every one with text |
| 1 | image | `.jpg` files where downloaded; captions in the media title |
| 2 | video | `.mp4` files, 22 of 23 with a duration |
| 3 | voice | an `.opus` file with a duration |
| 5 | location | latitude and longitude set |
| 6 | system | the commonly documented meaning (group notices); 95 here, to confirm in the live check |
| 7 | link | a URL and a preview title on all 6 |
| 8 | document | a `.pdf` file |
| 11 | gif | a duration on all 3, one an `.mp4` file |
| 15 | sticker | a `.webp` file |
| any other | other | 10, 14, 23, 30, 32, 41, 43, 59, 66, 71 and 75 occur and are not identified; 14 (161) and 66 (72) are the most common |

- Every message carries its `kind` and its `type_code`.
- `text` is `ZTEXT`. When a message has no text, `text` is its media title (an image's caption) if it has one, and otherwise null.
- Media files are never opened. A result says a photo was sent and gives its caption, nothing more.
- Codes 14 and 66 stay "other" until the live check identifies them. To do that, compare a few of them with the WhatsApp window, with Vince.

### Which chats

- 1:1 chats and groups are read, archived ones included.
- Status updates (type 3), broadcast lists (type 2) and removed chats are left out of both tools. Today those hold no messages, so leaving them out changes no current result.

### `whatsapp-chat`

Inputs:
- `chat` (str, required): "The chat to read: part of a person's or group's name, case ignored".
- `limit` (int, default 50, 1 to 1000): "Most messages to return: the newest ones, listed oldest first".
- `since` (str | None): "Messages at or after this Manila time, 'YYYY-MM-DD[ HH:MM]'".
- `until` (str | None): "Messages at or before this Manila time, 'YYYY-MM-DD[ HH:MM]'".
- A `since` later than `until` is bad usage (exit 2).

How the chat is found:
- A name equal to `chat`, case ignored, wins. Otherwise every name containing it is a match.
- One match is read.
- Several matches fail with a `ToolError`: '<n> chats match "<chat>": <name> (group, last message <time>), … Give more of the name.' It lists up to 20, most recent first.
- No match fails with: 'No chat matches "<chat>". Your most recent chats: <name>, …', with up to 20.

Result:
- `chat`: name, `kind` (`person` or `group`) and `archived`.
- `messages`: the newest `limit` messages within the window, oldest first. Each has `time` (Manila, 'YYYY-MM-DD HH:MM:SS'), `sender`, `from_me`, `kind`, `type_code` and `text`.
- `more_before`: whether older messages in the window were left out by the limit.

The rendered text starts with a header line: the chat name, its kind, how many messages and the time span. Then comes one line per message: `2026-12-18 13:19  ~Juan: text`. A non-text message shows its kind in brackets before the caption: `[image] caption`. When `more_before` is true, a closing line says older messages exist and to use `--since` or a larger `--limit`.

### `whatsapp-search`

Inputs:
- `query` (str, required, not blank): "Phrase to find in message text and captions, case ignored".
- `chat` (str | None): "Only this chat: part of a name, case ignored". It is matched as in `whatsapp-chat`, with the same refusals.
- `since` and `until`: as in `whatsapp-chat`.
- `limit` (int, default 50, 1 to 500): "Most matches to return, the newest ones".

How a message matches:
- The whole query is one phrase.
- A message matches when its `text`, as defined above, contains the phrase after both are case-folded. Case-folding makes "Ñ" match "ñ"; accents are not stripped.

Result:
- `query`.
- `matches`, newest first. Each has `chat`, `chat_kind`, `time`, `sender`, `from_me`, `kind`, `type_code` and `text`.
- `total`: every match in the window, which can be more than were returned.

The rendered text is one line per match, `2026-12-18 13:19  <chat> · ~Juan: text`. When matches were cut, a closing line says "<shown> of <total> matches" and to narrow with `--chat`, `--since` or a larger `--limit`. Against the real database (7,780 messages) a search answers in under two seconds.

### Docs and the trees

- `README.md`:
  - the features table gets a row: `whatsapp` | whatsapp-chat, whatsapp-search; needs WhatsApp Desktop installed and linked on this Mac | no;
  - "ten feature folders" becomes eleven;
  - a short WhatsApp section says what is read, where from, the history limit, the macOS permission, that nothing is sent or kept, and that the tools are never scheduled.
- `AGENTS.md`:
  - "one of ten flat feature folders (…)" becomes eleven and lists `whatsapp`;
  - a bullet under "Using the shed from an agent": the whatsapp tools read the owner's WhatsApp messages from WhatsApp Desktop's database and cannot send. Never add them to a scheduled job, because a run record would keep other people's messages on disk. When one says the database is missing or macOS refused it, tell the owner what it says, and never change privacy settings for them.
- `docs/DESIGN.md`: a new section 27, "WhatsApp is read from WhatsApp Desktop's own database". It records the four choices and what each rejected:
  - reading in place, read-only, over exports (by hand and out of date), a linked WhatsApp Web device through an unofficial library (against WhatsApp's terms, a ban risk, a long-running session) and the Business Platform (business numbers only);
  - reading in place over copying the file (the copy would miss what is still in the `-wal` file);
  - names over phone numbers;
  - no schedule.
  Section 22 keeps its "ten features" as history, with one line pointing to section 27.
- `GLOSSARY.md`: a WhatsApp heading with **Push name**: the name a WhatsApp user set for themselves, shown with a leading "~" when they are not in the owner's contacts. _Avoid_: nickname, display name.
- `CHANGELOG.md`: under `## [Unreleased]`, one line for the feature and its two tools.
- `tests/test_tree.py`:
  - `FEATURES` gets `"whatsapp": (["whatsapp-chat", "whatsapp-search"], False, [])`;
  - its docstring and `test_the_tools_tree_is_the_ten_features_each_with_a_complete_manifest` say eleven.
- `tests/test_cli.py`: both lists of the real features gain `whatsapp`, so the off line reads "Off: autorunner, meegle, whatsapp".

## Testing Decisions

- A good test runs a tool through `run`, loaded with `shed.registry.load_tool`, against a fake WhatsApp folder.
  - A test helper builds the folder in a temp directory: `ChatStorage.sqlite` and `ContactsV2.sqlite`, with the real table and column names (only the columns the tools read) and rows the test chooses.
  - `SHED_WHATSAPP_DIR` points at the folder.
  - The test asserts on the returned result and on `ToolError` messages, never on private helpers.
- **Seam 1, `whatsapp-chat`.** It proves that:
  - an exact name wins over a longer name that contains it, and part of a name with other case finds the chat;
  - several matches, and none, are refused with the chats listed, most recent first, at most 20;
  - the newest `limit` messages come back oldest first, `more_before` is true only when older ones were left out, and `since` and `until` bound the window in Manila time;
  - a sender comes out as the address-book name, else "~" plus the push name, else "someone"; the owner as "me"; and the other side of a 1:1 chat as the chat name;
  - each known code gives its kind, an unknown code gives "other" with its `type_code`, and an image without text carries its caption;
  - status updates, broadcast lists and removed chats are never read, and an archived chat is;
  - no phone number or JID from the fake rows appears in the result.
- **Seam 2, `whatsapp-search`.** It proves that:
  - a phrase matches across chats with case ignored, "ñ" included, newest first;
  - `chat`, `since` and `until` narrow the search;
  - `total` counts every match while `limit` cuts the list;
  - captions are searched;
  - a blank query is bad usage.
- **Seam 3, the reader's refusals and its hands-off reading.** It proves that:
  - a missing folder gives the "not at <path>" error;
  - a file that will not open (made unreadable with `chmod`) gives the "macOS refused" error;
  - a fake database missing a column the tools use gives the "has changed" error, naming the column;
  - after any run, the fake folder holds the same files with the same bytes, and no journal or WAL file was created.
  The real macOS refusal can't be faked, so its wording is checked only in the live check.
- `tests/test_tree.py` and `tests/test_cli.py` change as listed above.
- **Live check after the build** (by hand, with Vince, on the real database while WhatsApp is open):
  - `shed whatsapp-chat --chat <a 1:1 chat> --limit 10` matches the last ten messages in WhatsApp's window: times, senders and text;
  - a group read names senders as WhatsApp does;
  - `shed whatsapp-search --query <a word seen in a chat>` finds it in under two seconds;
  - one read goes through the `tool-shed-whatsapp` MCP server, to confirm it opens the database as the CLI does;
  - codes 6, 14 and 66 are compared with the window, and the kinds table is corrected where they are identified.
- Prior art:
  - `product-search`'s `test_tool.py`, which loads a tool and a sibling tool's module;
  - `browser-fetch`'s `test_tool.py`, which points `SHED_BROWSER_DIR` at a temp folder;
  - `tests/test_tree.py`.

## Out of Scope

- Listing chats (offered, not chosen). The no-match error lists the most recent chats instead.
- Scheduled jobs and alerts (offered, not chosen): no cron job, no Lark posts, no dashboard page. The tools are never to be scheduled.
- Exported chats (`.txt` or `.zip`) and anything from before Desktop was linked (2025-05-25 on this Mac).
- Sending, replying, reacting or marking as read, ever.
- Media files: opening them, returning their paths, transcribing voice notes or describing images.
- Reactions, the quoted message of a reply, edits, polls, view-once messages and deleted messages as such.
- Other WhatsApp apps: WhatsApp Business (its container `group.net.whatsapp.WhatsAppSMB.shared` exists on this Mac but is not read), the web version, phones and Windows.
- A skill (Vince, 2026-12-18: none for now). The tool descriptions and the AGENTS.md bullet say when to use the tools; a skill can follow if agents fail to reach for them.
- A row on the dashboard's Setup tab. The dashboard runs under launchd, and opening another app's data from there might raise the macOS "access data from other apps" prompt. That is untested.
- Phone numbers in results.

## Further Notes

- The evidence is from 2026-12-18. Only counts and column names were read: 16 chats (11 one-to-one, 3 groups, 1 broadcast list, 1 status) and 7,780 messages, from 2025-05-25 12:28 to 2026-12-18 13:19 Manila.
- The database is WhatsApp's private, undocumented format, so an update can rename or drop columns. The column check turns that into a clear error rather than wrong results. The kinds table is the part most likely to drift.
- On 2026-12-18 Claude Code's shell opened the database with no prompt. The MCP servers Claude Code starts run under the same app and are expected to open it too; the live check confirms it. A process macOS has not granted access to other apps' data may be prompted or refused. That is untested for launchd, which is one more reason for no job.
- After the build, run `shed features on whatsapp`, `shed update` (which registers `tool-shed-whatsapp` in Claude Code and Codex) and `shed start`. A new Claude Code session then sees the tools.
