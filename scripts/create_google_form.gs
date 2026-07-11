/**
 * Builds the "Naija Games Archive — Add / Claim Your Studio" Google Form automatically.
 * ZERO typing required. This creates the whole form (all questions, dropdowns, required
 * fields) in your Google account in a few seconds.
 *
 * HOW TO RUN (about 60 seconds):
 *   1. Go to  https://script.google.com  and sign in with your Google account.
 *   2. Click "New project".
 *   3. Delete whatever code is there, paste ALL of this file in, and click Save (💾).
 *   4. Click "Run" (▶). The first time, it asks for permission — click Review permissions,
 *      choose your account, "Advanced" ▸ "Go to project (unsafe)" ▸ Allow. (It's your own
 *      script creating your own form — this prompt is normal for personal scripts.)
 *   5. Open  View ▸ Logs  (or "Execution log"). It prints two links:
 *        • EDIT URL     — open the form to tweak it
 *        • RESPONDER URL — the public link you share with studios
 *
 * NEXT: in the form's Responses tab, create the response Sheet, then
 *       File ▸ Share ▸ Publish to web ▸ CSV, and hand that CSV link back to set FORM_CSV_URL.
 *       (Full steps: docs/google-form-setup.md)
 *
 * The question wording below matches what scripts/import_form.py looks for — safe to run as-is.
 */
function createNaijaGamesForm() {
  var form = FormApp.create('Naija Games Archive — Add / Claim Your Studio');
  form.setDescription(
    'Help map Nigeria’s game-development sector. This is a free, open dataset (CC BY-SA 4.0) ' +
    'by Apex Grid Technologies. Numbers you give are labelled “self-reported” until an ' +
    'independent public source corroborates them. Only report what you’re happy to make public.');
  form.setCollectEmail(false);       // no personal data collected
  form.setProgressBar(true);

  // 1
  form.addTextItem()
      .setTitle('Studio / developer name')
      .setRequired(true);
  // 2
  form.addMultipleChoiceItem()
      .setTitle('What type of studio is this?')
      .setChoiceValues(['Studio', 'Solo developer', 'Agency', 'Publisher', 'Not sure']);
  // 3
  form.addMultipleChoiceItem()
      .setTitle('How is it Nigerian?')
      .setChoiceValues(['HQ in Nigeria', 'Nigerian founder based abroad', 'Nigerian market focus', 'Not sure']);
  // 4
  form.addTextItem()
      .setTitle('City and State')
      .setHelpText('e.g. Lagos, Lagos');
  // 5
  form.addTextItem()
      .setTitle('Website');
  // 6
  form.addTextItem()
      .setTitle('LinkedIn (company or founder profile)')
      .setHelpText('Your strongest verification anchor — also works as proof of ownership. We store the link only; we never scrape LinkedIn.');
  // 7
  form.addTextItem()
      .setTitle('Other links (X / itch / Play / Steam / GitHub)');
  // 8
  form.addMultipleChoiceItem()
      .setTitle('Are you submitting your own studio?')
      .setChoiceValues(['Yes — this is my studio', 'No — I know of it']);
  // 9
  form.addTextItem()
      .setTitle('Proof of ownership link (for self-claims)')
      .setHelpText('A link from your official site/social confirming you represent this studio.');
  // 10
  form.addTextItem()
      .setTitle('Total downloads (optional)')
      .setHelpText('Numbers only; commas are fine.');
  // 11
  form.addTextItem()
      .setTitle('Team size / staff (optional)');
  // 12
  form.addTextItem()
      .setTitle('Year founded (optional)')
      .setHelpText('e.g. 2020');
  // 13
  form.addTextItem()
      .setTitle('Annual revenue in USD (optional)');
  // 14
  form.addTextItem()
      .setTitle('Funding raised in USD (optional)');
  // 15
  form.addTextItem()
      .setTitle('Number of games shipped (optional)');
  // 16
  form.addParagraphTextItem()
      .setTitle('Games shipped — titles & platforms (optional)')
      .setHelpText('One per line, e.g. “Yoruba Legends — Google Play”');
  // 17
  form.addParagraphTextItem()
      .setTitle('Anything else the sector should know? (optional)');

  Logger.log('✅ Form created.');
  Logger.log('EDIT URL:       ' + form.getEditUrl());
  Logger.log('RESPONDER URL:  ' + form.getPublishedUrl());
}
