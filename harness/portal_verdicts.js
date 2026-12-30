// Read Adobe's moderation verdicts out of the contributor portal.
//
// WHY THIS FILE EXISTS
// --------------------
// Reading round 3 by hand took about an hour of clicking, and the thing that cost the
// time was not the clicking: it was that the obvious routes do not work.
//
//   * The Not accepted tab shows ONE file's reason at a time, in the right-hand panel,
//     and only for the tile that is selected. The other 99 tiles on the page carry no
//     text at all: their DOM is an <img> and nothing else, so screen-scraping the grid
//     yields thumbnails and no verdicts.
//   * There is no listing API that returns the reasons. The reason comes from a separate
//     request, GET /en/content/<id>/history, fired when a tile is clicked.
//   * The file list itself is in the page's redux store, not in the DOM, and the store is
//     not on `window`. It is reachable only through a React fiber on any tile.
//   * `originalName` is in the store, which is what matters: the portal's own titles are
//     ours, but only the original filename ties a verdict back to a file on disk.
//
// HOW TO RUN IT
// -------------
// In the browser tool, with the portal open and already signed in (never automate the
// login), navigate to the tab you want and paste the body of one section below into
// javascript_tool. Sign-in is the account owner's; this only reads pages they are already looking at.
//
//     https://contributor.stock.adobe.com/en/uploads/rejected    verdicts + reasons
//     https://contributor.stock.adobe.com/en/uploads/review      still pending
//
// A caution that cost real confusion in round 3: the Not accepted tab holds the entire
// history, which on an old account is mostly a legacy backlog, and camera filename
// prefixes repeat across eras. **Filter by creationDate, never by filename prefix.**
//
// One privacy note. The history payload includes the moderator's email address. It is
// another person's personal data and it does not belong in this repository: count the
// distinct values if the spread of moderators is the question, and do not write the
// addresses to a file or send them anywhere.

// ---------------------------------------------------------------------------
// 1. Reach the redux store, which is not on window, and keep it for later calls.
// ---------------------------------------------------------------------------
function findFiber(el) {
  for (const k in el) if (k.startsWith('__reactFiber$')) return el[k];
}
let f = findFiber(document.querySelector('[role="option"]'));
let store = null;
while (f) {
  const p = f.memoizedProps;
  if (p && p.value && p.value.store && p.value.store.getState) { store = p.value.store; break; }
  f = f.return;
}
window.__STORE = store;           // reuse this instead of walking the tree again
JSON.stringify(Object.keys(store.getState()));

// ---------------------------------------------------------------------------
// 2. The current page's files. One page is 100 tiles; page through the pager for more.
//    `creationDate` is the UPLOAD date, which is how a submission round is identified.
// ---------------------------------------------------------------------------
const c = window.__STORE.getState().content;
const rows = Object.keys(c).filter(k => /^\d+$/.test(k)).map(k => c[k])
                .filter(o => o.creationDate >= Date.parse('2026-11-16'));   // <-- set this
JSON.stringify(rows.map(o => o.originalName + '|' + new Date(o.creationDate).toISOString().slice(0, 10)));

// ---------------------------------------------------------------------------
// 3. The reason per file. Five at a time, so the portal is not hammered.
//    causeLabel is Adobe's INTERNAL wording and it is not the text the contributor is
//    shown. Round 3's mapping:
//        cause 9  "Tech problems"          -> the page shows QUALITY ISSUES
//        cause 4  "Property issues"        -> the page shows the IP refusal text
//                 "Similar auto rejected"  -> an automated near-duplicate check, no human
// ---------------------------------------------------------------------------
const out = [];
for (let i = 0; i < rows.length; i += 5) {
  const chunk = rows.slice(i, i + 5);
  const res = await Promise.all(chunk.map(o =>
    fetch('/en/content/' + o.id + '/history', { headers: { Accept: 'application/json' } })
      .then(r => r.json()).catch(e => ({ err: String(e) }))));
  chunk.forEach((o, j) => out.push({ f: o.originalName, t: o.title, h: res[j] }));
}
window.__H = out;
JSON.stringify(out.map(o => [o.f, o.h && o.h.causeLabel]));

// ---------------------------------------------------------------------------
// 4. Optional: how many distinct moderators, without recording who they are.
//    Round 3 used this to establish that one moderator issued 25 of 31 refusals.
// ---------------------------------------------------------------------------
const ids = {}; let n = 0; const tab = {};
window.__H.forEach(o => {
  const e = (o.h && o.h.email) || '?';
  if (!(e in ids)) ids[e] = 'M' + (++n);
  const m = ids[e], cause = (o.h && o.h.causeLabel) || '?';
  tab[m] = tab[m] || {};
  tab[m][cause] = (tab[m][cause] || 0) + 1;
});
JSON.stringify(tab);

// ---------------------------------------------------------------------------
// 5. ADDED 2026-12-15, round 5. Four things this file was missing.
// ---------------------------------------------------------------------------
//
//   a) `?page=N` WORKS ON EVERY TAB. /en/uploads/review?page=2,
//      /en/portfolio?sort_by=create_desc&page=2, and so on. That is how 112 pending
//      and 162 accepted were enumerated without touching a pager control.
//
//   b) THE PORTFOLIO PAGE HAS NO [role="option"]. Start the fiber walk from an <img>
//      instead; everything else in section 1 is unchanged.
//
//   c) THE HISTORY PAYLOAD NAMES AN ACTOR ON ACCEPTANCES TOO. This file and CLAUDE.md
//      both said accepted files do not record who approved them. THEY DO - 114 of the
//      162 one trip acceptances carry an `email`. Nobody had looked, because rounds
//      1 to 4 only ever queried the refusals. A `null` email is an ABSENCE, not a
//      finding: it may be an automated decision or a field the API omits.
//
//   d) `creationDate` CLUSTERS INTO UPLOAD SESSIONS, and on this trip the nine sessions
//      are the nine batches exactly, with no file crossing a boundary. Group by gaps
//      over 60 s. That is what made "is the moderation order sequential or random"
//      answerable at all - see the round 5 section of CLAUDE.md.
//
// The status codes seen so far:   1 Data complete -> 22 Waiting for MASS moderation
//                                 22 -> 4  Online          22 -> 5  Refused
//                                 state_remind_to_complete = the Reminder tab, a request
//                                 for a release, NOT a refusal.
//
// There are SIX tabs, and a file missing from the portal is only established by checking
// all of them: /en/uploads (New), /review, /reminder, /rejected, /logs/failure
// (Upload issues), /releases, plus /en/portfolio. a frame was found absent that way.

// ---------------------------------------------------------------------------------
// 6. READ THE SHAPE OF THE ACTOR, NOT JUST WHETHER TWO OF THEM DIFFER.
//    Added 2026-12-16, after round 5 built a headline on an actor that is not a person.
//
// Round 5 counted five distinct `email` values across 114 decisions, labeled them
// M1..M5, and reported "zero crossover in 114 human decisions". On 2026-12-16 one of
// those five decided 18 files in a day across SEVEN batches and BOTH upload days, and
// issued both similar-content refusals. It is a service account.
//
// TWO CHEAP STRUCTURAL TESTS, neither of which records an address anywhere:
//
//   a) GROUP BY DOMAIN. The four human-looking actors share one domain; the service
//      account sits on a different one. Assign DOMAIN_1, DOMAIN_2... and print those.
//
//   b) MASK THE LOCAL PART and look at the pattern - replace [a-z] with a and [0-9]
//      with 9. The humans came out as short plain words (6 to 10 letters); the service
//      account as a long hyphenated three-token string. A mailbox and a robot do not
//      look alike and the difference survives masking.
//
// DO BOTH BEFORE CALLING AN ACTOR A PERSON. An actor count is the denominator of every
// claim about who moderated what, and getting it wrong invalidates the claim without
// making it look wrong.
//
// AND: "Similar auto rejected" (cause 8) DOES carry an actor - the service account.
// The 2025 record says that label means no human was attached, which is right about
// the human and wrong about the field being empty. Do not read a populated `email` as
// evidence a person looked at the file.
//
// PRIVACY, unchanged and absolute: count distinct values, group them, mask them. Never
// write an address to a file, never send one anywhere, never put one in a message.

// ---------------------------------------------------------------------------------
// 7. THE DOMAIN TEST IN SECTION 6 IS WRONG. Corrected 2026-12-17, one day later.
//
// Section 6 said: group the actors by domain, and the service account is the one on its
// own domain. **A plainly human numbered-moderator account then turned up on the service
// account's domain** - local part three letters plus five digits, issuing a single
// ordinary cause-9 quality refusal. So the domain split separates TWO ORGANIZATIONS,
// not humans from automation.
//
// WHAT SURVIVES, and use these instead:
//
//   a) THE LOCAL-PART SHAPE. Masked with [a-z]->a and [0-9]->9, the three classes seen
//      so far are distinct:
//          aaaaaa / aaaaaaaaaa          plain words   - human moderators, domain A
//          aaa99999                     numbered      - human moderator, domain B
//          aaaaaaaaa-aaaaaaaaaa-aaaa    hyphenated    - the service account, domain B
//      A hyphenated multi-token local part is the automation signature.
//
//   b) BEHAVIOR, WHICH IS THE STRONGER TEST. The service account made 42 of the last 43
//      decisions, across ALL NINE batches and both upload days, in 48 hours, and issues
//      BOTH the cause-8 similar refusals AND bulk acceptances. No human account in this
//      data has ever crossed an upload day.
//
// AND THE THING THAT WAS NOT KNOWN UNTIL 2026-12-17: **ADOBE AUTO-ACCEPTS.** Twelve
// acceptances in one day all carried the service account with cause=null, status 22->4.
// Do not read an acceptance as evidence a person looked at the file.
//
// THE GENERAL LESSON, now paid for twice in three days: a structural argument about
// these accounts built on ONE round's worth of values gets falsified by the next round.
// State the shape, state the behavior, and wait for a second round before promoting
// either to a claim about who or what an actor is.
