import { useEffect, useState } from 'react'

const emptyFaq = { question: '', answer: '' }

export default function FaqManager({ api }) {
  const [faqs, setFaqs] = useState(null)
  const [draft, setDraft] = useState(emptyFaq)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    api.faqs(controller.signal)
      .then((result) => { if (!controller.signal.aborted) setFaqs(result.faqs) })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [api])

  async function save(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const faq = await api.saveFaq(draft.id, { question: draft.question, answer: draft.answer })
      setFaqs((previous) => draft.id ? previous.map((item) => item.id === faq.id ? faq : item) : [faq, ...previous])
      setDraft(emptyFaq)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  async function remove(id) {
    setBusy(true)
    setError('')
    try {
      await api.deleteFaq(id)
      setFaqs((previous) => previous.filter((faq) => faq.id !== id))
      if (draft.id === id) setDraft(emptyFaq)
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="site-card">
      <h2>FAQs</h2>
      <form className="site-fields" onSubmit={save}>
        <label htmlFor="faq-question">Question</label>
        <input id="faq-question" value={draft.question} required maxLength={200}
          onChange={(event) => setDraft({ ...draft, question: event.target.value })} />
        <label htmlFor="faq-answer">Answer</label>
        <textarea id="faq-answer" value={draft.answer} required maxLength={1000} rows={3}
          onChange={(event) => setDraft({ ...draft, answer: event.target.value })} />
        <div className="site-actions">
          <button className="site-button" type="submit" disabled={busy || !faqs || !draft.question.trim() || !draft.answer.trim()}>
            {busy ? 'Working…' : draft.id ? 'Save FAQ' : 'Add FAQ'}
          </button>
          {draft.id && <button className="site-button-secondary" type="button" onClick={() => setDraft(emptyFaq)}>Cancel</button>}
        </div>
      </form>
      {error && <p className="site-error" role="alert">{error}</p>}
      {faqs?.length > 0 && (
        <ul className="site-faq-list">
          {faqs.map((faq) => (
            <li key={faq.id}>
              <strong>{faq.question}</strong>
              <p>{faq.answer}</p>
              <div className="site-actions">
                <button className="site-button-secondary" type="button" disabled={busy} onClick={() => setDraft(faq)}>Edit</button>
                <button className="site-button-secondary" type="button" disabled={busy} onClick={() => remove(faq.id)}>Delete</button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
