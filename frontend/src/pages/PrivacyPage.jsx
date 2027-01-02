import './PrivacyPage.css';

const out = { target: '_blank', rel: 'noreferrer' };

export default function PrivacyPage() {
  return (
    <div className="page wrap">
      <div className="page__head">
        <h1>What Ragcipe keeps about you</h1>
        <p>Last changed on 2 January 2027.</p>
      </div>
      <div className="privacy">
        <section className="tray">
          <h2>Without an account</h2>
          <ul>
            <li>Your ingredients, settings, latest recipes and shopping list stay in your browser.</li>
            <li>Recipes you save are stored in Ragcipe’s database under a random number that only your browser knows.</li>
          </ul>
        </section>
        <section className="tray">
          <h2>With an account</h2>
          <ul>
            <li>Google tells Ragcipe your name, email address and profile picture. Ragcipe never sees your password.</li>
            <li>Your saved recipes and shopping list are stored with your account.</li>
            <li>Your diet, allergies and other settings still stay on each device.</li>
          </ul>
        </section>
        <section className="tray">
          <h2>When you search, ask or send a photo</h2>
          <ul>
            <li>Your ingredients, settings, questions and photos go to Ragcipe’s server and on to Google’s Gemini, which reads them to answer you. Ragcipe doesn’t store your photos.</li>
            <li>If the recipe book has too little, your ingredients, diet, protein, cuisine, spice and cooking time go to Tavily, a web search service.</li>
            <li>The server remembers a search for up to a day, without your name, so that repeating it is instant.</li>
            <li>It counts requests by network address to prevent misuse. Its logs can contain that address and your ingredients.</li>
          </ul>
        </section>
        <section className="tray">
          <h2>Who else is involved</h2>
          <p>Supabase stores accounts, recipes and lists. Render runs the server and Vercel the website. GitHub keeps private daily backups of accounts, saved recipes and lists. Ragcipe has no adverts and doesn’t sell your data.</p>
        </section>
        <section className="tray">
          <h2>Deleting it</h2>
          <p>Remove recipes and list items whenever you like. “Delete account” on your account page deletes your account and everything in it straight away. Backups can still contain what you deleted for up to 30 days. They are only used to recover lost data. Clearing your browser’s data removes what is kept there.</p>
        </section>
        <section className="tray">
          <h2>Questions</h2>
          <p>Ask on <a href="https://github.com/Ayuga01/ragcipe/issues" {...out}>Ragcipe’s GitHub page</a>. Questions there are public, so leave out private details.</p>
        </section>
      </div>
    </div>
  );
}
