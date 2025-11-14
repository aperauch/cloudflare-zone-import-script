# Cloudflare Zone Import Script

Automate Cloudflare zone creation and configuration from a CSV file. This script handles everything from zone creation to DNS configuration and bulk redirects.

## What This Script Does

For each zone in your import CSV file, the script will:

1. **Create the zone** in your Cloudflare account
2. **Upgrade to Enterprise plan** (or specified license type)
3. **Enable Foundation DNS** for enhanced DNS infrastructure
4. **Import DNS records** using auto-discovery (excludes apex NS records)
5. **Enable Cloudflare proxy** on A, AAAA, and CNAME records (with smart exclusions*)
6. **Add zone to Bulk Redirect List** (if specified)

*Proxy is automatically skipped for records starting with `_` or containing certain keywords (domain, autodiscover, mail, ftp, vpn).

All operations are tracked in a rollback file, allowing you to undo changes if needed.

**⚠️ Important**: After running this script, you MUST update your domain registrar's nameserver (NS) records to point to the Cloudflare nameservers provided in the script output. Your zones will not be active until this step is completed.

---

## Complete Setup Guide for macOS

### Step 1: Install Homebrew

Open Terminal and install Homebrew (macOS package manager):

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

Follow the on-screen instructions. After installation, add Homebrew to your PATH (the installer will show you the exact commands).

### Step 2: Install Python 3

```bash
brew install python3
```

Verify installation:

```bash
python3 --version
```

### Step 3: Install Git

```bash
brew install git
```

Verify installation:

```bash
git --version
```

### Step 4: Clone the Repository

```bash
cd ~/Documents
git clone https://github.com/aperauch/cloudflare-zone-import-script.git
cd cloudflare-zone-import-script
```

### Step 5: Create Virtual Environment and Install Dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Note**: You'll need to activate the virtual environment each time you use the script:
```bash
source .venv/bin/activate
```

### Step 6: Create Cloudflare API Token

1. Go to https://dash.cloudflare.com/profile/api-tokens
2. Click **"Create Token"**
3. Click **"Create Custom Token"**
4. Give it a name like "Zone Import Script"
5. Set the following **Account** permissions (all **Edit**):
   - Bulk URL Redirects
   - Transform Rules
   - Account Rulesets
   - Rule Policies
   - Account Filter Lists
   - Billing
   - Account Settings

6. Set the following **Zone** permissions (all **Edit**):
   ![Required API Token Permissions](API_Token_Permissions.png)

7. Under **Account Resources**, select your account
8. Under **Zone Resources**, select "All zones" (or specific zones if preferred)
9. Click **"Continue to summary"** then **"Create Token"**
10. **Copy the token** - you won't be able to see it again!

### Step 7: Find Your Cloudflare Account ID

1. Log into https://dash.cloudflare.com
2. Click on any domain (or go to your account home)
3. Look in the right sidebar under **"API"** section
4. Copy the **"Account ID"** (32-character hex string)

Alternatively, the Account ID is visible in your browser's URL bar:
```
https://dash.cloudflare.com/<ACCOUNT_ID>/...
```

### Step 8: Configure Environment Variables

Create a `.env` file in the project directory:

```bash
nano .env
```

Add your credentials:

```bash
CF_API_TOKEN=your_api_token_here
CF_ACCOUNT_ID=your_account_id_here
```

Save and exit (`Ctrl+O`, `Enter`, `Ctrl+X`).

**Important**: The `.env` file is already in `.gitignore` and will not be committed to git.

### Step 9: Create Your Import CSV File

Create a file named `import.csv`:

```bash
nano import.csv
```

Add your zones (one per line):

```csv
Zone Name,Zone Type,License Type,Enable Foundation DNS,DNS Record Source,Enable Cloudflare Managed Ruleset,Bulk Redirect List ID
example.com,Full,Ent,True,Auto,False,cb2b8deeeee048e9b90d15aeab30f1f8
another.com,Full,Ent,True,Auto,False,cb2b8deeeee048e9b90d15aeab30f1f8
```

**CSV Column Descriptions:**

| Column | Required | Options | Description |
|--------|----------|---------|-------------|
| Zone Name | Yes | Domain name | The domain to create (e.g., `example.com`) |
| Zone Type | No | `Full`, `Partial` | Default: `Full` |
| License Type | No | `Free`, `Pro`, `Ent` (Enterprise) | Default: `Free` |
| Enable Foundation DNS | No | `True`, `False` | Use Cloudflare's premium DNS | 
| DNS Record Source | No | `Auto`, `Cloudflare`, `Custom`, or file path | How to import DNS records |
| Enable Cloudflare Managed Ruleset | No | `True`, `False` | Enable WAF managed ruleset |
| Bulk Redirect List ID | No | UUID (32-char hex) | Add zone to bulk redirect list |

**DNS Record Source Options:**
- `Auto` - Cloudflare scans existing DNS records automatically (recommended)
- `Cloudflare` - Use Cloudflare defaults only
- `Custom` - Skip DNS import
- File path - Import from JSON file (e.g., `dns_records.json`)

**Finding Bulk Redirect List ID:**
1. Go to https://dash.cloudflare.com
2. Select your account → **Bulk Redirects**
3. Click on your redirect list
4. The List ID is in the URL: `.../lists/<LIST_ID>`

### Step 10: Run the Script

Make sure your virtual environment is activated:

```bash
source .venv/bin/activate
```

Run the import:

```bash
python3 cf_zone_setup.py --import-file import.csv
```

The script will:
- Read credentials from `.env` file
- Process each zone in `import.csv`
- Display progress in real-time
- Create output files: `results.csv`, `rollback.csv`, `cf_zone_setup.log`

**Example with explicit credentials:**

```bash
python3 cf_zone_setup.py \
  --api-token YOUR_TOKEN \
  --account-id YOUR_ACCOUNT_ID \
  --import-file import.csv
```

### Step 11: Check Results

After the script completes, review these files:

**results.csv**
- Summary of all operations
- Zone IDs, nameservers, DNS import status
- Any errors encountered

**rollback.csv**
- Tracks all changes made
- Used to undo operations if needed
- Automatically archived after successful rollback

**cf_zone_setup.log**
- Detailed logs of all operations
- Useful for troubleshooting
- Contains API call details

### Step 12: Update Nameservers at Your Registrar ⚠️

**CRITICAL STEP**: Your zones will NOT be active until you update the nameservers at your domain registrar!

After running the script, you'll see output like this:

```
============================================================
CLOUDFLARE NAMESERVERS FOR example.com
============================================================
  • blue.ns.cloudflare.com
  • mira.ns.cloudflare.com
============================================================
⚠️  IMPORTANT: Update your DNS registrar to use these nameservers!
   The zone will not be active until NS records are changed at your registrar.
============================================================
```

**How to update nameservers:**

1. **Log into your domain registrar**
   - Examples: GoDaddy, Namecheap, Google Domains, Hover, etc.
   - Go to your domain management page

2. **Find the nameserver/DNS settings**
   - Usually labeled: "Nameservers", "DNS Settings", or "Domain Settings"
   - Look for an option to use "Custom nameservers"

3. **Replace existing nameservers**
   - Remove the current nameservers (usually 2-4 entries)
   - Add the Cloudflare nameservers shown in the script output
   - Example for `example.com`:
     ```
     blue.ns.cloudflare.com
     mira.ns.cloudflare.com
     ```

4. **Save changes and wait for propagation**
   - DNS propagation typically takes 15 minutes to 48 hours
   - Most changes are visible within 1-2 hours

**Verify nameserver update:**

```bash
# Check current nameservers
dig NS example.com +short

# Or use nslookup
nslookup -type=NS example.com
```

You should see the Cloudflare nameservers once propagation is complete.

### Step 13: Rollback Changes (if needed)

To undo all changes:

```bash
python3 cf_zone_setup.py --rollback-file rollback.csv
```

This will:
- Delete zones that were created
- Remove bulk redirect entries
- Disable Foundation DNS
- Remove imported DNS records (best-effort)

After a successful rollback, the script automatically:
1. Archives the rollback file with timestamp: `rollback_ARCHIVE_20241114_083000.csv`
2. Clears the original `rollback.csv` for the next run

**Rollback specific zones only:**

```bash
# Rollback by zone name
python3 cf_zone_setup.py --rollback-file rollback.csv --zone-name example.com

# Rollback by zone ID
python3 cf_zone_setup.py --rollback-file rollback.csv --zone-id abc123...
```

**Preview rollback without making changes:**

```bash
python3 cf_zone_setup.py --rollback-file rollback.csv --dry-run
```

### Step 14: View Logs

**View logs in Terminal:**

```bash
# View entire log
cat cf_zone_setup.log

# View last 50 lines
tail -n 50 cf_zone_setup.log

# Follow log in real-time (during script execution)
tail -f cf_zone_setup.log

# Search for errors
grep ERROR cf_zone_setup.log

# Search for warnings
grep WARNING cf_zone_setup.log
```

**Open log in text editor:**

```bash
# Open with default text editor
open cf_zone_setup.log

# Open with nano
nano cf_zone_setup.log

# Open with Visual Studio Code (if installed)
code cf_zone_setup.log
```

---

## Advanced Usage

### Dry Run Mode

Test your configuration without making changes:

```bash
python3 cf_zone_setup.py --import-file import.csv --dry-run
```

This will:
- Validate your CSV file
- Check API credentials
- Verify bulk redirect lists exist
- Show what would be done (but doesn't create zones)

### Force Mode

Update existing zones (use with caution):

```bash
python3 cf_zone_setup.py --import-file import.csv --force
```

### Cloudflare Proxy Behavior

The script automatically enables Cloudflare's proxy (orange cloud) on all A, AAAA, and CNAME records, with smart exclusions:

**Records that WILL be proxied:**
- `example.com` (A/AAAA/CNAME)
- `www.example.com` (A/AAAA/CNAME)
- `blog.example.com` (A/AAAA/CNAME)
- `api.example.com` (A/AAAA/CNAME)
- `shop.example.com` (A/AAAA/CNAME)

**Records that will NOT be proxied (automatic exclusions):**
- `_dmarc.example.com` - starts with `_`
- `_acme-challenge.example.com` - starts with `_`
- `_domainkey.example.com` - starts with `_`
- `subdomain.example.com` - contains "domain"
- `autodiscover.example.com` - contains "autodiscover"
- `mail.example.com` - contains "mail"
- `webmail.example.com` - contains "mail"
- `ftp.example.com` - contains "ftp"
- `vpn.example.com` - contains "vpn"

**Why these exclusions?**
- **Records starting with `_`**: Used for verification (DMARC, ACME challenges, domain keys) - must remain DNS-only
- **domain**: Generic subdomains that may need direct access
- **autodiscover**: Microsoft Exchange/Outlook autodiscovery - must resolve directly
- **mail/webmail**: Email servers need direct DNS resolution for proper MX routing
- **ftp**: FTP servers typically require direct connection without proxy
- **vpn**: VPN endpoints need direct access for tunnel establishment

All exclusions are case-insensitive and logged in the output.

### Custom DNS Records from File

Create a JSON file with your DNS records:

**dns_records.json:**
```json
[
  {
    "type": "A",
    "name": "example.com",
    "content": "192.0.2.1",
    "ttl": 3600,
    "proxied": true
  },
  {
    "type": "A",
    "name": "www.example.com",
    "content": "192.0.2.1",
    "proxied": true
  },
  {
    "type": "MX",
    "name": "example.com",
    "content": "mail.example.com",
    "priority": 10
  }
]
```

Reference it in your CSV:

```csv
Zone Name,Zone Type,License Type,Enable Foundation DNS,DNS Record Source,Enable Cloudflare Managed Ruleset,Bulk Redirect List ID
example.com,Full,Ent,True,dns_records.json,False,
```

---

## Troubleshooting

### "Module not found" errors

Make sure your virtual environment is activated:

```bash
source .venv/bin/activate
```

Then reinstall dependencies:

```bash
pip install -r requirements.txt
```

### "Authentication failed" errors

- Verify your API token is correct in `.env`
- Check that the token hasn't expired
- Confirm the token has all required permissions

### "Account ID not found" errors

- Verify your Account ID is correct in `.env`
- Ensure it's a 32-character hex string (no spaces or dashes)

### DNS auto-discovery fails (HTTP 500)

This is a known Cloudflare API issue. The script now retries 3 times automatically. If it still fails:

1. Use a DNS records JSON file instead
2. Or import DNS manually after zone creation

### Bulk redirect validation fails

- Verify the Bulk Redirect List ID is correct
- Ensure your API token has "Bulk URL Redirects - Edit" permission
- Check that the list exists in your account

### Zone is created but not working

**Most common cause**: Nameservers not updated at your registrar!

Check if nameservers are pointing to Cloudflare:

```bash
dig NS example.com +short
```

If you see your registrar's nameservers instead of Cloudflare's:
1. Log into your domain registrar
2. Update nameservers to the Cloudflare nameservers shown in the script output
3. Wait 15 minutes to 48 hours for DNS propagation

**Cloudflare nameserver format examples:**
- `blue.ns.cloudflare.com`
- `mira.ns.cloudflare.com`
- Foundation DNS nameservers end with `.foundationdns.com`, `.foundationdns.org`, or `.foundationdns.net`

---

## File Structure

```
cloudflare-zone-import-script/
├── cf_zone_setup.py          # Main script
├── requirements.txt           # Python dependencies
├── .env                       # Your credentials (create this)
├── .env.example               # Template for .env
├── helpers/                   # Helper modules
│   ├── constants.py
│   ├── csv_utils.py
│   ├── dns_records.py
│   ├── dns_utils.py
│   ├── logger.py
│   ├── redirects.py
│   ├── rollback.py
│   ├── rulesets.py
│   └── zones.py
├── import.csv                 # Your zones (create this)
├── results.csv                # Generated: operation results
├── rollback.csv               # Generated: rollback tracking
├── rollback_ARCHIVE_*.csv     # Generated: archived rollbacks
└── cf_zone_setup.log          # Generated: detailed logs
```

---

## Security Best Practices

- ✅ Never commit `.env` file to git (already in `.gitignore`)
- ✅ Use API tokens, not API keys
- ✅ Set minimum required permissions on tokens
- ✅ Rotate tokens periodically
- ✅ Delete tokens when no longer needed
- ✅ Keep `rollback_ARCHIVE_*` files for audit trail

---

## Support

For issues or questions:
- Check the logs in `cf_zone_setup.log`
- Review this README's troubleshooting section
- Check [Cloudflare API Documentation](https://developers.cloudflare.com/api/)

---

## License

This script is provided as-is without warranty. Use at your own risk.
