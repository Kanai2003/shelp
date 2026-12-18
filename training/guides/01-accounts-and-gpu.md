# 01 · Accounts and GPU (once)

You need two free accounts: **Kaggle** (the GPU) and **Hugging Face** (where the base
models live). The notebooks always download the base models **straight from Hugging Face**
using your token; they never use Kaggle's own *Models* pages. Gemma also needs Google's
terms accepted on Hugging Face (Kanai already did this; see C). Allow 15 minutes.
Websites rename buttons from time to time; if a label differs slightly, look for the
closest match.

## A. Kaggle account

1. Open **https://www.kaggle.com** and click **Register** (top right).
2. Choose **Register with Google** or **Register with your email**. Pick a username and
   accept the terms.
3. **Verify your phone number.** Without this, Kaggle won't let a notebook use a GPU or
   the internet, and both are needed.
   1. Click your **profile picture** (top right) → **Settings**.
   2. Find **Phone verification** → **Verify** (or *Not verified*). Enter your number and
      the code from the SMS.
4. While you're in Settings, note your **GPU quota**: about **30 hours per week**, which
   resets weekly. One `shelp:s135` run uses roughly half an hour, and `shelp:g270`
   one to one and a half hours.

> You turn the GPU on per notebook, not here (guide 03, step 3). Always pick
> **GPU T4 x2**, never **GPU P100**: current PyTorch no longer supports the P100.

## B. Hugging Face account and token

1. Open **https://huggingface.co/join**, sign up with an email and password, and click the
   link in the confirmation email. Your account can't download gated models until the email
   is confirmed.
2. **Create a read token**. The notebooks read it from the secret `HF_TOKEN` to download
   the base models. It's required for Gemma and used for SmolLM2 too when present:
   1. Click your **profile picture** (top right) → **Settings** → **Access Tokens**
      (https://huggingface.co/settings/tokens).
   2. Click **+ Create new token**.
   3. **Token type: Read**. **Name:** `kaggle-shelp`.
   4. Click **Create token** and **copy it now**. It starts with `hf_` and is shown only
      once. Paste it somewhere safe, such as your password manager.
   5. Treat it like a password. Never paste it into a notebook cell or anything you share.
      It goes into the notebook's **Secrets** (guide 03 step 5 / guide 04 step 4).

## C. Gemma's terms (needed for `shelp:g270` only)

> **Already done:** Kanai has accepted the Gemma terms on Hugging Face. Access belongs to
> the *account*, so it only works with a token from that same account. To confirm, open
> https://huggingface.co/google/gemma-3-270m-it while logged in: you should see the
> **Files and versions** tab with files and no "Acknowledge license" box. The notebook
> also checks this in cell 5 before downloading anything.

If you ever use a different Hugging Face account:

1. While logged in, open **https://huggingface.co/google/gemma-3-270m-it**.
2. At the top of the model page there is a box saying you need to agree to share your
   contact information / acknowledge the license. Click **Acknowledge license**
   (or **Agree and access repository**).
3. Read the Gemma terms on the next screen and confirm.
4. Reload the model page. When the box is gone and you can see the **Files and versions**
   tab with files listed, access is granted. It is usually instant.

Gemma is free to fine-tune and use; Google just asks everyone to accept its use policy
first. SmolLM2 has no such gate, so `shelp:s135` works without a token.

## D. Google account for Colab (alternative only)

If you plan to use Colab (guide 04) instead of Kaggle, you only need a normal Google
account. Open **https://colab.research.google.com** once and sign in. No phone check is
needed. The free tier gives a T4 for a few hours at a time, when available.

## Checklist

- [ ] Kaggle account, phone verified
- [ ] Hugging Face account, email confirmed
- [ ] Hugging Face read token copied (`hf_…`)
- [x] Gemma terms accepted on `google/gemma-3-270m-it` (done by Kanai; the token must come from that account)

Next: [02 · Pack and upload the data](02-pack-and-upload-data.md)
