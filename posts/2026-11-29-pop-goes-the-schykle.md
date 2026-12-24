---
title: "Pop!_Goes the Schykle"
date: "2026-11-29"
slug: pop-goes-the-schykle
---

## Exploring Pop!\_OS 26.04 and the COSMIC Desktop

It's not very often we get new desktop environments, and even less often that we get one that isn't a fork of an existing desktop. System76 announced COSMIC back in 2021 after running into limitations building their system on top of GNOME via extensions. In 2024, the first alpha releases were sent out, and in 2025, the first release of Pop!\_OS featuring COSMIC was out. I tinkered with it a tiny bit, but never really gave it a proper go. I'm a GNOME user at heart, and in general I don't tend to try new desktops the way I once used to. Pop!\_OS may just change that!

![](/assets/images/pop-goes-the-schykle/iX6xwLKl.png)

### Installation and minor gripes

When I first booted into the live USB, I did run into a couple of issues as I had forgotten to disable Secure Boot. This is something I'd really like to see support for in the future, but for the purposes of this exercise, is merely a sidenote. Once I got to the desktop, I was greeted by a very familiar installer! The same one I used a few years back to install Pop!\_OS when COSMIC was based on GNOME. As it was then, it was extremely fast, straightforward, and most importantly... encrypted by default. My only real complaint about the installer is that it still installs with Ext4 as the root filesystem. BTRFS is mature enough at this point and provides more than enough benefit to be used for root, and in the future it'd be great to see this get changed! Aside from that, the installation was so unbelievably fast that I spent very little time looking at the live system or installer. On to the real deal!

### Logging in

One thing I noticed when I rebooted after installation was how incredibly quickly I went from my laptop's splash screen to the login screen. On every system I've used in the past month, it has taken a moment to be able to enter my decryption key and properly start the boot process, but that happened almost instantaneously here and I still don't understand why, but I love it. After entering my decryption key, the boot process was wicked quick, which if I recall correctly, is likely due to the use of systemd-boot rather than GRUB. Cleaner. Faster. Better.

The same goes for the login screen. I was able to start typing in my password without having to click into the text box manually, which means the folks at System76 are working hard to squash bugs, as I do recall this being a quirk in the past.

After I logged in, I was greeted by a welcome screen where I could connect to WiFi, select my region (for timezone purposes), and even gave me a couple of tips for navigating COSMIC. I feel comfortable with the balance they've struck with how much is in that welcome screen. There's not too much packed in to make it feel tedious, but just enough to feel like I've got the basics configured. Great stuff.

### What's in the box

By default, there's a relatively slim selection of apps/software installed and I very much appreciate this. A focused experience is usually a good sign. I'd love to see some work done on cleaning up extraneous menu entries that probably shouldn't be there, like multiple fcitx options, one or two of which can't be removed without deleting the entire desktop environment. The same applies to the language selector. Ultimately, these should be sections within the Settings app, not standalone entries in the apps list. Aside from that, the selection of COSMIC apps is just about complete, with a terminal, software store, image viewer, media viewer, file manager, and system monitor (my personal favorite).

There are some really thoughtful features baked into the COSMIC apps, and I quite like that overall, they've been designed to be functional. Definitely a 'do one thing and do it well' approach, at least from my experience.

I've also discovered one of my favorite features that I use on macOS quite often is actually something that has been built into COSMIC Files! When a file is selected, pressing `Space` previews the file without actually opening it and starting up another window/process. I can see what a photo looks like without opening it, allowing me to make sure I pick the right version of a thumbnail or an edited photo without having multiple windows sprawl across my desktop...

![](/assets/images/pop-goes-the-schykle/Hm68ru6U.gif)

Oh wait... there is no sprawl. Because I've tiled my desktop!

### The best windows are tiled

By default, Pop!\_OS will launch new windows in the same way you're probably used to in most desktop environments. I believe this is an intentional choice, making the desktop more familiar/approachable to most people who don't generally use tiled desktops. With just a flip of a toggle though, all your float are belong to tile. Open a window and watch it scale to make full use of your workspace. Open another window and watch them both scale to share that space evenly. Open another window? Yet another split.

What's awesome about this is that I haven't had to deal with having windows on top of each other, cluttering up my visible space with files and tasks I can't even see without shuffling through the pile. Instead, I can just slide between items I can actually see, never losing sight of what I have on each workspace. Unlike other tiling systems I've used in the past, COSMIC doesn't restrict me from choosing, even on a per-window basis! I can choose to float a single window on top of a tiled workspace, which can be handy if there's one thing I want to do that is always visible, like a terminal process I need to keep an eye on while I work on other things. Just pressing `Ctrl`+`G` will toggle a window between floating and tiling. COSMIC handles the switch between the two modes remarkably well.

![](/assets/images/pop-goes-the-schykle/rI2RbXg1.gif)

### Getting apps

There's no use in an operating system without apps! (remember Windows mobile?). Pop!\_OS has the COSMIC Store, a really nicely done app store with the ability to install apps from Flatpak as well as the core OS repositories (Ubuntu and Pop!\_OS repos). With few exceptions, it seems most things come from Flatpak, which is generally the right choice, as it keeps dependency trees cleaner and reduces the risk of things breaking during updates down the line.

![](/assets/images/pop-goes-the-schykle/dvbU0B63.png)

COSMIC Store has a bit of work to do on the smoothness of UI interactions. It can feel a bit jittery/janky (pressing `Ctrl`+`F` to search for apps when you've already got an existing query doesn't highlight the existing one, meaning you have to clear the text field manually before typing), but the functionality is there. Installing apps is lightning fast, and I've been able to rapidly queue app installs without any hitches whatsoever. Selecting an app from the list or query is instant. No waiting, weird page reloads, etc. It just works and it's great!

There's a little subsection of the store labeled "Made for COSMIC" and it features apps that seem to explicitly target COSMIC, like "Camera", which I've installed to be able to make use of the webcam on my laptop. At the time of writing, there's just under 30 apps in this section and I'm sure it'll continue to grow!

### Stability and reliability

Overall, I've had a fantastic time with Pop!\_OS on my laptop. I've only been running it for a few days now, but I was genuinely expecting things to break. New desktops are always prone to unusual hitches and strange crashes but I haven't had a single session crash even when spamming window management hotkeys and opening a flurry of apps on the same workspace. I've even spent a little bit of time testing Chrome and Firefox back-to-back to see if I notice any performance differences, which meant having nine windows (four Chrome and four Firefox with a System Monitor window) tiled on one workspace running a Jetstream benchmark to observe differences in multi-core usage. COSMIC handled this perfectly fine and didn't slow down a single bit even when switching to other workspaces and spawning new windows in the middle of this.

![](/assets/images/pop-goes-the-schykle/8YNnMFW5.png)

As I continue to use Pop!\_OS and do more with it, I'm excited to see how it holds up. I can't say I'm in any way worried about stability at this point, which is very impressive, because there are desktops that have been around for many years which I am certainly less confident in. Very, very impressive to be at this stage so early on in its life.

### An exciting future

So far my experience has been fairly positive. I know that COSMIC is being actively developed, meaning new features and fixes will happen all the time. Despite little papercuts here and there, nothing has been a real hindrance because the core desktop experience has been so well-done. Almost every feature I think I need is present, the only bugs I've run into are relatively minor (mostly quirks with animations or text fields, notifications looking bad, etc.) but nothing that actually impacts the quality of using the desktop to get things done.

Pop!\_OS implements COSMIC as a "rolling" desktop, meaning I won't have to worry about it getting stale over time as I tend to expect from most Ubuntu-based distributions. I get all the benefits of the Ubuntu LTS base with the goodies of System76's work on faster kernel and graphics stack rollouts. It's a beautiful blend, and probably the first time I've been genuinely excited and interested in trying a new distribution and desktop since I switched to Silverblue for most things some number of years ago.

Massive thanks to the System76 folks for their hard work on COSMIC. Looking forward to what comes down the pipe next!
