---
title: "A home for my scratch"
date: "2026-12-25T21:22:49"
slug: a-home-for-my-scratch
---

## Using Antigravity to create my blog

When Antigravity first released some time back, I had tried it without really having anything to accomplish with it. Most everything I'd ask for at the time, I'd just be able to do in a simple thread in Gemini. Now I do have a task for it, and so far it's been handling it wonderfully!

![](/assets/images/a-home-for-my-scratch/Creating_blog_with_floating_UI_b0ec4707.jpg)

I've provided it the task of helping me not only set up GitHub pages for my blog, but also handle the DNS records for my domain in Cloudflare. On top of that, importing my existing writing via the markdown files I had saved, migrating assets/media over from where they were hosted at the time (called via link in markdown), and also visually inspecting my current blog site to make sure things maintain a similar structure as I quite liked it.

### What I started with

Initially I'd post most things to Medium, but that started feeling like it was "too much”. It has ads, optional paywalls, and really wants everyone to have an account. What I really wanted was something simple that you could just read and be done with. So then I used a service called Write as, which is based on ActivityPub, so it federates with other services like Mastodon, for instance. Simple markdown files become posts, and media is hosted via a sister service called Snap as, and can be called via link using standard Markdown features. It’s quite nice, but not without flaw.

I found that it was still a little restrictive, as the only things I could control were the posts themselves. I couldn’t change how they looked, how thumbnails for social previews looked, branding, etc. On top of that, uploading posts often resulted them getting stuck as “scheduled” to some future date, with no good UI for just forcing it to publish. Time for a change. There I was with a bunch of markdown files and dream.

### What I asked for

I wasn’t really sure just how “smart” Gemini was going to be, but I’ve seen folks ask it for some pretty complex things and it’s pumped it out quite impressive results. So I set Antigravity to use one of the orchestrator modes, which I *think* allows it to address things via multiple models according to necessity.

Taking into account all of Google’s praise about multimodal abilities and intelligent context awareness, I told it I wanted a blog using GitHub Pages, what domain I wanted to use, explained that I wanted something minimal using the Inter font, and told it that I’d need a way to update it as well. I even pointed it to my existing blog via URL, expecting it to just download the page and read through it. To my surprise, it launched a mini-browser and *visually* inspected the page. Yay for multimodality!

![My initial prompt](/assets/images/a-home-for-my-scratch/Screenshot-2026-12-25-at-18.43.44.png)

### What I got

It shouldn’t come as a surprise, but I suppose the novelty of it all hasn’t worn off yet. It took its time running through the process, applying what it saw on my existing blog post to a new repository on my GitHub configured with Pages. It applied a width restriction to align with what Write as used, as well as adding support for dark mode, which I didn’t have before.

It then gave me the steps for how to properly configure my DNS records, which I actually just told it to do for me, and then it did! Now, what it couldn’t do was input GitHub’s “challenge” token into my DNS records, which was fine. A single record that probably should require human interaction is a fair cost! Nothing I haven’t done before, and likely something I’ll do again in the future! Job done!

### Importing and migrating content

Next step was actually getting things where they should be. This could be as simple as just dumping the markdown files in the folder, committing the change, and then letting GitHub build the page. But markdown files are plain text, meaning the images I have don’t exist in the file itself. On Write as, they offered a tool called Snap as, which is effectively an image pastebin that you can link to, and that’s where every image I had in every post would point. Rather than downloading them all or finding the right ones somewhere on my computer ([which isn’t always an easy task for me](https://blog.schykle.com/do-you-know-where-your-files-are/)), I gave Gemini the folder of articles I had written, then told it to “correct all of the media links” and import those files into GitHub and point to those instead.

![My import prompt](/assets/images/a-home-for-my-scratch/Screenshot-2026-12-25-at-18.44.08.png)

Not only did it import all of the posts, pull down the linked media and re-link it in the GitHub repository, it even took the liberty of correcting a link I had between two blog posts and updating it with a link to the current version of it on the new site! On top of that, it fixed dates and formatting issues I had created to work around weird quirks with share text on the old blog.

![Gemini taking the liberty of fixing things up](/assets/images/a-home-for-my-scratch/Screenshot-2026-12-25-at-18.44.18.png)

### Tweaking and tuning

So the site works and it works better than I had expected it to. Now what? Well, in the words of DJ Casper, “we’re gonna get funky”.

I wanted some color and perhaps a bit of motion, so I decided to ask for it. I started by finding a color wheel picker online, which then created a palette based on a couple of colors I chose. A grid of 16 squares with varying shades of a few colors that should work together. I imported this into Antigravity and asked Gemini to apply the color palette to my blog. I also asked it to show me what it looked like first, and it actually started up a local server to view the changes in, allowing me to decide if I liked it first!

It worked, of course... So then I asked for more! I asked for images and thumbnails to have a gently glowing, animated border on them! And yet again... it worked. I asked for a couple of changes here and there, adjusting the animation speed, background gradients, etc. until I got to a version of it that I really loved!

### Share previews for links

Something I wasn’t aware of initially was that websites do not just inherently have “previews”. These are generated by the site, and while some apps will produce previews or at least preview text of their own if they can’t find one, most do not.

As I touched on earlier, there were some quirks on the old blog that resulted in me having to make weird formatting choices because social previews would render escape characters despite them being hidden on the site itself.

Thanks to the power of... AI? That was never a concern with the new setup. I asked it for thumbnail previews for link sharing, told it that I want a default thumbnail and a per-post thumbnail. It not only handled that, but explained how it did it, what tools it would use to generate these assets moving forward, where they’d go, and the details of how they’d be shown.

### A home for my scratch

Blog 2.0, I might call it. Not much different functionally from my previous blog, but *now in Technicolor*. It’s somewhat cathartic to write and to share. Having control over how I do it is very satisfying, even if the extent to which I leverage that control is fairly minimal. Since I had such luck with Antigravity for the blog, I asked it to create my landing page as well. [“Schykle’s Stuff”](https://schykle.com)

Very Linktree inspired, a clean page with a title, a few links, and nothing more. The difference is that there’s no ads, accounts, subscriptions, etc. Just a static page with some fancy CSS to give it a bit of color and flow. Adding my links to the page was as easy as just asking Gemini. Though, I’ve sifted through the GitHub just to make sure I knew how it worked to do it myself, too!

I’ve added a “Home” button to the blog, making it easy to navigate back to my landing page in case you clicked through, and made sure it was visible from every part of the blog, even when browsing the post archive.

I’m very impressed with the results I got from using Antigravity, and I’m sure folks with more ambitious goals could extract far more from it than I do. Ultimately, it’s nice to just have a page for myself at the end of the day, with the things I want on it and nothing more. A place for my thoughts, *a home for my scratch*.
