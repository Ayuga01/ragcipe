import { Suspense, lazy, useEffect, useRef, useState } from 'react';
import { api } from '../utils/api';

// The Markdown renderer is only needed once there is an answer to show.
const loadMarkdown = () => import('react-markdown');
// Without it, the answer is shown as it was written.
const plainText = { default: ({ children }) => <p>{children}</p> };
const Markdown = lazy(() => loadMarkdown().catch(() => plainText));

const SUGGESTIONS = ['Can I make this ahead?', 'How do I store leftovers?', 'How do I make it milder?'];

export default function RecipeChat({ recipe, profile, messages, setMessages }) {
  const [text, setText] = useState('');
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState('');
  const messagesRef = useRef(null);

  // Keep the newest message in view.
  useEffect(() => {
    messagesRef.current.scrollTop = messagesRef.current.scrollHeight;
  }, [messages.length, asking]);

  const ask = async (question) => {
    if (!question || asking) return;
    setAsking(true);
    setError('');
    setText('');
    setMessages((all) => [...all, { role: 'user', content: question }]);
    loadMarkdown().catch(() => {});
    try {
      const { answer } = await api.recipeChat(recipe, question, messages, profile);
      setMessages((all) => [...all, { role: 'assistant', content: answer }]);
    } catch (err) {
      // Put the question back so it can be sent again.
      setMessages((all) => all.slice(0, -1));
      setText(question);
      setError(err.isLimit ? err.message : `That question wasn't answered: ${err.message}`);
    } finally {
      setAsking(false);
    }
  };

  return (
    <section className="tray chat">
      <div className="chat__inside">
        <h2>Ask about this recipe</h2>
        <div ref={messagesRef} className="chat__messages" aria-live="polite">
          {messages.map((message, index) => (
            message.role === 'user' ? (
              <p key={index} className="chat__question">{message.content}</p>
            ) : (
              <div key={index} className="chat__answer">
                <Suspense fallback={<p>{message.content}</p>}>
                  <Markdown>{message.content}</Markdown>
                </Suspense>
              </div>
            )
          ))}
          {asking ? <p className="chat__pending">Thinking…</p> : null}
        </div>
        {messages.length || asking ? null : (
          <ul className="chat__suggestions">
            {SUGGESTIONS.map((question) => (
              <li key={question}>
                <button type="button" className="button" onClick={() => ask(question)}>{question}</button>
              </li>
            ))}
          </ul>
        )}
        {error ? <p className="error" role="alert">{error}</p> : null}
        <form
          onSubmit={(event) => {
            event.preventDefault();
            ask(text.trim());
          }}
        >
          <input
            className="field"
            aria-label="Your question"
            placeholder="Your question"
            maxLength={500}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <button type="submit" className="button" disabled={!text.trim() || asking}>Ask</button>
        </form>
      </div>
    </section>
  );
}
