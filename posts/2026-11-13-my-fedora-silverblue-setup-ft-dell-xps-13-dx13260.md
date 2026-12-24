---
title: "My Fedora Silverblue Setup (Ft. Dell XPS 13 (DX13260))"
date: "2026-11-13"
slug: my-fedora-silverblue-setup-ft-dell-xps-13-dx13260
---

## Easier and harder than you'd expect!

A number of years back, I had written a guide of sorts for a clean Fedora Silverblue install on the then-current generation Dell XPS 13. I covered the basic installation steps I took, packages I stripped and/or layered, Flatpak repositories, and some fixes for driver issues. Now, I'm doing the same for the current generation XPS 13, and it seems not much has changed! Installation is easier than it's ever been and honestly not the important part. That being said, let's dig in...

### Installation

#### Prerequisites

There are a few important steps we want to do before popping in that USB stick and proceeding with the installation. The first, clearing the internal SSD and configuring the appropriate Secure Boot settings. By default, the XPS 13 ships Windows 11 and only accepts Windows’ Secure Boot keys. I use the secure erase function via the system UEFI menu. This ensures that there’s no data on the internal SSD, though this isn’t strictly necessary, it makes it easy not to worry about potential errors when the installer tries to read partitions on the drive.

As for the Secure Boot settings, enable “custom settings” in the UEFI and enable “Microsoft UEFI CA”. This will allow the system to recognize the shim that Fedora will provide/use. I spent a looong time troubleshooting this, and some distributions will just not work at all, but Fedora seems to have the shim shams to whim wham!

#### The installation

Plug that USB drive into the system and power it on. It should boot into the right device as there's no longer an operating system on the internal SSD. Alternatively, you can always smack the F12 button to get to the boot device menu! Select "Install Fedora 45" at the top, and hit Enter. After a few moments, the system should eventually boot into the new web-based installer. It's nice, clean, and fairly self-explanatory. Most of it is just a matter of hitting next/continue until it's done. The only settings I really advise paying attention to are the disk encryption option (ENCRYPT YOUR INSTALL, THERE IS ZERO REASON YOU SHOULD BE SKIPPING THIS!) and setting the system hostname, which by default just tries to guess based on what your network assigns to it. Continue until the last step, wait until the system finishes installation, and hit that beautiful blue "Reboot" button!

### The actually interesting and opinionated part!

#### Creating an account and installing updates

The first thing you should be greeted with is a popup window that allows you to choose some basic system settings including creating a user account and setting a password. This is all fairly straightforward and I can't really tell you what your username should be, but I'm partial to 'schykle' for pretty obvious reasons!

From there, you'll be tossed into your actual GNOME session! Skip the tour because you're clearly too cool for that, and open up GNOME Software. Ignore the popup to install additional third-party repositories and head straight for that Updates tab.

By now, the system should already be processing an update in the background. In this instance, you really do just have to wait a bit. You should eventually see two categories for updates. One is going to be a Secure Boot database update, and the other is going to be updates for your operating system and its components. Do both! Then use the restart and install/restart and update option to reboot your system.

#### Yoinking out Fedora Flatpaks and Firefox

There's a lot of heavy opinions about Fedora including and defaulting to their own Flatpak builds with Silverblue. We can skip the details there because my opinions have already been documented! Pop open a terminal and let's clean it up. Here's what I typically do to resolve this and remove the existing filtered Flathub repo:
```
rpm-ostree override remove firefox firefox-langpacks fedora-flathub-remote && flatpak uninstall org.fedoraproject.MediaWriter org.gnome.Calculator org.gnome.Calendar org.gnome.Characters org.gnome.Connections org.gnome.Contacts org.gnome.Decibels org.gnome.Extensions org.gnome.Logs org.gnome.Loupe org.gnome.Maps org.gnome.Papers org.gnome.Snapshot org.gnome.TextEditor org.gnome.Weather org.gnome.baobab org.gnome.clocks org.gnome.font-viewer && flatpak remote-delete flathub
```

From there, restart your system!

In the past, I used to just remove the Fedora Flatpak repository entirely, but there are some provided libraries and resources that are worth keeping it for, even if we're going to install all of our actual apps using Flathub.

#### Other extraneous packages I remove...

If you'd like, there are a few other things I remove as someone who does not use GNOME extensions or the classic session. I also remove the Fedora Bookmarks package, among a couple of other things. Similar to the initial section of the previous command block, these would be removed with `rpm-ostree override remove`.

Packages I remove:
```
fedora-bookmarks fedora-chromium-config fedora-chromium-config-gnome gnome-shell-extension-apps-menu gnome-classic-session gnome-shell-extension-window-list gnome-shell-extension-common gnome-shell-extension-places-menu gnome-shell-extension-launch-new-instance gnome-shell-extension-background-logo gnome-system-monitor gnome-tour yelp
```

My reasoning for removing the GNOME System Monitor and Yelp are that I prefer the Resources Flatpak instead of GNOME System Monitor, and I never really use the Yelp/Help application.

#### Re-adding the *real* Flathub

Pop open a terminal and run this command to re-add the Flatpak repository:
```
flatpak remote-add flathub https://flathub.org/repo/flathub.flatpakrepo
```

From there, Flathub should now be available in GNOME Software, and when you search for apps to install, whether it be Firefox, Calculator, etc., you'll have the option between the Fedora Linux Flatpak repository or the Flathub repository. It is almost always beneficial to just use the Flathub repository.

Should you decide you actually don't care for the Fedora repo at all and want to remove it so Software always uses Flathub, run this command:
```
flatpak remote-delete fedora
```

This will remove the Fedora Flatpak repository and any of the packages installed from it.

### Uh-oh! My system keeps hanging!

#### Driver issues with Intel Xe graphics? I've got you.

One of the fixes I've had to apply to my system is disabling a couple of power saving features for the display. Namely, self refresh and panel powersaving state. To do this, you need to enable a couple of boot arguments using our old friend, `rpm-ostree`! Pop open a terminal and enter the following:
```
rpm-ostree kargs --append="xe.enable_dc=0" --append="xe.enable_psr=0"
```

From there, reboot your system and enjoy stability!

### Some tweaks I recommend!

#### Shutdown on lid close

One of my favorite tweaks is setting my laptop to shut down when I close the lid. I do this for two main reasons. The first is just the peace of mind that when I close my laptop, it's in a state where it's most secure: powered off and encrypted. The second is that I'm far less likely to have closed it and forgotten it in sleep mode for extended periods of time. There's very few instances where what I'm doing can't be easily picked back up by opening closed tabs, or just whatever apps I typically use anyway. Here's how to do it!

Edit or create the file `/etc/systemd/logind.conf` using `nano` (because it's the best), and ensure the following contents are present:
```
[Login]
HandleLidSwitch=poweroff
HandleLidSwitchDocked=ignore
HandleLidSwitchExternalPower=poweroff
LidSwitchIgnoreInhibited=no
```

Save the file and restart. These settings mean that if the lid is closed when on battery or plugged in, it will shut down. However, when docked, it will not, in case you're plugged into external displays and accessories where you'd likely not want it to be open while using it! It also includes a line that tells it not to ignore processes that typically stop shutdown (like background updates).

You might be wondering... "But, what if I ever want to put it to sleep?" Fear not... You can still put the laptop to sleep by typing "Sleep" or "Suspend" into GNOME search, or by pressing the power button (just make sure you set that to trigger suspend in GNOME Settings!). You can safely close the lid when the device is asleep and it will remain in sleep state and resume when opened. Poweroff will only be triggered if the device is awake.

#### Recommended apps

I have some recommendations on apps that you should probably have and are available from Flathub!

1) Resources - A modern system monitor
2) Pika Backup - A backup application using Borg on the backend
3) Apostrophe - A simple yet powerful markdown editor
4) GNOME Weather - Integrates into the notifications center for forecasts
5) GNOME Clocks - If you're someone who manages things across time zones, setting world clocks lets you see them in the notifications center at any given time

Aside from these, some of the best apps for Linux and GNOME in particular are on the [Apps for GNOME website!](https://apps.gnome.org/)

### The conclusion you've all been waiting for!

Look, I'm not going to tell you that there's only one way to set things up, I'm just going to tell you the *best* way. (Just kidding... *unless...*) These are just the steps I've taken to have a really clean and suitable install for my needs. Getting Secure Boot working properly was actually the biggest hurdle for me. This laptop does not seem to play nicely with third-party certificates, and thankfully Fedora seems to have been blessed because it works the way it should! Getting just about everything installed as a Flatpak is honestly the way to go. Rely on Toolbox, the built in container system, for software that you need to run that isn't installed on the core operating system, and limit the number of packages you layer on the core operating system as much as possible. For all things good and true, do not layer Steam, use the dang Flatpak!
