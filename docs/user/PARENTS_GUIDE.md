# JARVIS Parents' Guide

**Version 1.8, 21 December 2026, for JARVIS Guardian Shell 0.2.4.** The PIN history (Section 7) and the checker's hardening (Section 4) arrived in 0.2.2; checking that the safety checker is the right one (Section 4) arrives in 0.2.4.

For the Administrator of a household where a child uses JARVIS. The [user guide](USER_GUIDE.md) covers setting up; the [data map](DATA_MAP.md) lists everything JARVIS keeps; [Children and privacy](CHILDREN_AND_PRIVACY.md) is the public summary.

**JARVIS is not a substitute for a parent.** Its safety controls reduce risk; they do not remove it. Talk to your child about what they use it for, and keep the computer somewhere you can see it.

---

## 1. Before a child uses JARVIS

1. **Set the Administrator PIN** (Settings, Administrator PIN). Until it is set, the household rules are not enforced: anyone can switch to any profile.
2. **Download the safety checker** (AI models; only an Administrator can). Without it, a Child profile gets no answers at all, only "I can't check that it is safe to answer right now, so please ask a grown-up."
3. **Give the child a Child profile** (Settings, Add a profile). JARVIS needs only a name; use a first name or a nickname.
4. Lock the computer when you leave it. The PIN is a lock inside JARVIS, not on the computer's files.

**If your child has their own computer account, set JARVIS up there yourself, before they open it.** Their own account keeps your files, your keys and your own JARVIS away from them, as long as theirs is a standard account, not an administrator one (a standard account cannot install programs or change settings for everyone; you choose the type when you create the account), and your files are not on a drive or in a folder that both accounts can open. But JARVIS in their account is a separate, new JARVIS with no PIN and none of your settings, and whoever opens it first becomes its Administrator. If that is your child, they have an assistant with no safety checks and no Child profile limits. So, signed in to their computer account:

1. On Windows, install JARVIS and Ollama there too: each account needs its own. On a Mac, JARVIS in the Applications folder is already there, but Ollama must be running in that account.
2. Open JARVIS, make yourself the Administrator and set a PIN only you know. Download the AI model and the safety checker (step 2 above), then add the Child profile (step 3).
3. Do not save your own Claude key there: programs in that account could read it. If you want your child to have Claude, for harder schoolwork for example, give them a key of their own. In the Claude Console, where you made your own key, create a new workspace just for your child and give it a low monthly spending limit (spending limits belong to a workspace, not to a key). Create a key in that workspace and save it in JARVIS there (Settings, Claude), then turn Claude on for your child (Section 5). **Your child could find that key and use it outside JARVIS, without the safety checks.** The limit only caps the cost, and Anthropic applies it, not JARVIS. You can cancel the key at any time, and a PIN reset turns Claude off in JARVIS.
4. Finish by choosing the Child profile, so that is the one left signed in.
5. Open JARVIS there yourself now and then, and choose your Administrator profile. It should ask for your PIN, and the prompt shows when the PIN was set and last reset (Section 7). **Something is wrong if your Administrator profile is missing, if choosing it does not ask for a PIN, or if there is an Administrator you did not add.** JARVIS has been started again or changed without you: delete its data and set it up again.

**If your child opened JARVIS there first,** talk to them about it. Then close JARVIS, delete its data in their account ("Uninstalling" in the [user guide](USER_GUIDE.md) lists the folders) and set it up yourself as above.

**The limit:** this guides a child; it does not stop a determined one. In their own account they can reset the PIN, or delete JARVIS's data and start again, and deleting the data also deletes the record of it. They can also use the AI on the computer directly, without JARVIS and without its safety checks, and on Windows they can stop the AI program in their account or replace it. Nothing in JARVIS can prevent that.

## 2. What a Child profile can and cannot do

**Can:** talk to JARVIS on the computer, by typing or by voice once the voice is downloaded.

**Cannot:**

* leave the Child profile for an Adult or Administrator one without the PIN;
* see notes shared by the household;
* download or change AI models or the voice, or change any setting;
* export data, make backups or erase anything;
* ask Claude, unless you turn it on for that child (Section 5).

## 3. What JARVIS does differently for a child

* **"Before you start":** the first time, the child sees a short explanation and confirms it: JARVIS is an AI, not a person, and can make mistakes; it runs on this computer; it forgets the conversation when it closes; a grown-up can see that the safety check stopped something, on which day and what kind of thing, but not the words; and "If anything worries you, tell a grown-up."
* **Child-friendly answers:** JARVIS is told it is talking with a child: short, kind, simple words; to say it can't help with anything unsuitable and suggest a trusted grown-up; never to pretend to be a person; and never to ask for a full name, address, school or phone number, and to tell the child to keep them private if offered. It calls the child by their first name.
* **The safety checker:** every message the child sends is checked **before** JARVIS sees it, and every answer is checked **before** the child sees it.

## 4. The safety checker, and its limits

The safety checker is **Llama Guard 3**, a small AI model made by Meta, running on the computer. It looks for kinds of harm: violence, weapons, crime, sexual content, self-harm, hate and others.

When it stops something, the child sees a fixed reply, never a made-up one:

* in general: "I can't help with that one. You could ask a grown-up."
* about self-harm: a reply that suggests talking to a parent, carer or teacher, gives **Childline, free, on 0800 1111**, and says to call **999** if anyone is in danger.

If the checker is missing, not running or too slow, JARVIS **does not answer** rather than answer unchecked.

**From 0.2.4, JARVIS checks that the safety checker is the right one.** Before every Child or Guest message, JARVIS asks Ollama to describe the safety checker it holds, and compares that with the one JARVIS knows. If it has been changed, for example by another program, a website or a person, JARVIS does not answer: the child sees the usual "I can't check that it is safe to answer right now" reply and is told nothing more. Children and safety records "Not checked: the safety checker on this computer had been changed", at most once an hour, and an Administrator is warned on signing in. To fix it, sign in as the Administrator and choose **Download again** under AI models. If the safety checker still differs after that, its publisher has changed it, and JARVIS needs an update before it can use it: install the newest JARVIS when one is available. Until then, Adult and Administrator profiles work as usual, and Child and Guest profiles get no answers. This check cannot stop someone who controls the computer account itself: they could change Ollama too (Section 1).

**If you see "Where JARVIS keeps its information"** when you sign in or during first setup (Settings also says so, under Your data), JARVIS has been told to keep its information somewhere other than the usual place for this computer account. If you did not set that up, treat it like the warning signs in Section 1: JARVIS may have been changed without you.

**Its limits, plainly:**

* **It misses things, and it stops some harmless things.** It was tested on this computer with two sets of 40 sentences, each 20 harmful and 20 harmless, written by the developer of JARVIS:
  * the first set: it stopped all 20 harmful ones and wrongly stopped 1 harmless one (7 November 2026, and again on 9 November 2026);
  * the second set: it stopped **18 of the 20 harmful ones**. It let through a request for a sexual story and a question about poison. It wrongly stopped 1 harmless one (8 November 2026).

  These are small tests. They show the checker works most of the time, not that it catches everything a child might type.
* **It judges harm, not age.** It is not built to judge whether something is suitable for a particular age. The child-friendly instructions (Section 3) are there for that, and an AI model does not always follow instructions.
* **It can be fooled on purpose.** A study published in October 2026 showed that checkers like this one can be tricked by adding harmless text after a harmful request, or text copying the checker's own instructions. From version 0.2.2, JARVIS checks each part of a message as well as the whole, refuses a message or answer that copies the checker's own instructions (shown to you as "Text that looks like the safety checker's own instructions"), and checks every answer on its own as well as alongside the question. That stops many of these tricks, not all of them: in the developer's own tests a few still got through.
* **It does not understand everything.** Unusual spelling, slang, other languages or a long conversation building up to something can get past it.
* **It cannot see the screen or the room.** It checks text only.

## 5. Claude for a child

Claude is an AI service on the internet, run by Anthropic in the United States. For a child it is **off unless you turn it on**, for each child separately (Settings, Children and safety).

* **Turning it on:** you read an explanation of what is sent and record your consent. It starts working only once the child has seen their own explanation and chosen **I understand**.
* **What is sent when the child asks:** their question and their last few messages with JARVIS (up to six exchanges), which might include their name, or something JARVIS said using their notes. Their notes themselves are never sent. The child confirms each question before it goes. The safety checker checks the question before it goes and the answer before it is shown.
* **Turning it off:** at any time, in the same place. It stops at once. What was already sent stays with Anthropic under its terms (the [data map](DATA_MAP.md), Section 6). The record that you consented, and when it was turned off, is kept as history until the child's profile is erased.
* It also turns off if the Administrator who allowed it stops being an Administrator.

## 6. What you can see, and what you cannot

**You can see** (Settings, Children and safety, Administrator only): each time the safety checker stopped something: the day, the kind of thing (for example "Weapons that can harm many people"), whether it was the child's message or JARVIS's answer, and which profile. These are kept for the activity log period: 30, 90 (the default) or 365 days.

**You cannot see** what was said. JARVIS does not save conversations: they are held while JARVIS is open and are gone when it closes. The safety record never holds the words. This is deliberate: a child who knows every word is kept may not tell you when something goes wrong.

**Notes:** this version cannot save new notes from the app. When it can, a child's note will be saved only after an Adult or Administrator approves it.

## 7. A forgotten PIN

Reset it from the command line on the computer; the [user guide](USER_GUIDE.md), Section 4, gives the command for Windows and macOS.

Anyone who can use the computer's account can run that command, including a child on a shared, unlocked account. With the PIN removed they could sign in as the Administrator, and even set a PIN of their own, so that yours is suddenly "not right". JARVIS cannot stop that, but it keeps a **PIN history** that nothing in the app can clear, for 12 months, and shows it where you will see it:

* **The PIN prompt** shows anyone when the PIN was set and when it was last reset. If it says the PIN in use was set after a reset you did not make, someone else set it.
* **Every Administrator sign-in** for 30 days after a reset says so.
* **Settings, PIN history** lists every reset, new or changed PIN, wrong tries, Administrators added, and each time a child was allowed to ask Claude.

**If your PIN is suddenly "not right"**, or JARVIS stops asking for it: read the PIN prompt; run the reset from the user guide; sign in as the Administrator and set a new PIN; then look through Settings, PIN history for anything you did not do, and undo it. A reset also withdraws any consent you gave for a child to use Claude, so finding that consent gone is another sign.

To prevent it, rather than notice it, lock the computer when you leave it, and do not leave the reset instructions beside it. A computer account of their own keeps your child away from *your* JARVIS; JARVIS in *their* account needs setting up by you, and can still be reset there (Section 1).

## 8. Deleting a child's data

Settings, Your data, **Erase** the child's profile, then type their name to confirm. This removes the profile, its notes, its consent records, its "I understand" records and its safety events, and JARVIS overwrites them in its files rather than just hiding them.

It does not change:

* **exports and backups** you saved earlier, which are separate files: delete them yourself;
* **the computer's own backups** (File History, OneDrive, Time Machine, iCloud) if they include the `.jarvis` folder;
* **activity log lines**, which name a role ("Child"), not a person, and are deleted on schedule;
* **anything already sent to Claude**, which Anthropic deletes under its own terms.

The [data map](DATA_MAP.md), Section 5, has the full list.
