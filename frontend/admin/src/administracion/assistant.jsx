import {useRef, useState} from 'react';
import {createAdminApi} from '../admin-api.mjs';

export function AdminAssistant({onBack, onExpire}) {
  const [question, setQuestion] = useState('');
  const [attempt, setAttempt] = useState(null);
  const [reply, setReply] = useState(null);
  const [failure, setFailure] = useState('');
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);

  async function send(event) {
    event.preventDefault();
    const text = question.trim();
    if (!text || sending.current) return;
    const pending = attempt?.question === text ? attempt : {question: text, clientKey: crypto.randomUUID()};
    setAttempt(pending);
    setReply(null);
    setFailure('');
    sending.current = true;
    setBusy(true);
    try {
      const {api} = createAdminApi({timeout: 45000});
      const answer = await api('/v1/assistant', {method: 'POST', json: pending});
      if (answer?.clientKey !== pending.clientKey || typeof answer.answer !== 'string' || typeof answer.model !== 'string') {
        setFailure('No se pudo confirmar la respuesta. Puedes recuperar la misma solicitud.');
        return;
      }
      setReply(answer);
    } catch (error) {
      if (error.status === 401) onExpire();
      else setFailure(error.message);
      if (error.status >= 400 && error.code !== 'AI_REQUEST_EXISTS' && error.code !== 'INVALID_RESPONSE') setAttempt(null);
    } finally {
      setBusy(false);
      sending.current = false;
    }
  }

  return (
    <section className="card admin-assistant-panel" aria-labelledby="admin-assistant-title">
      <button type="button" className="secondary-action" onClick={onBack}>Volver al panel</button>
      <h1 id="admin-assistant-title">Asistente COLEGIA</h1>
      <p>Demostración supervisada. Usa preguntas generales y datos ficticios. Las respuestas pueden contener errores.</p>
      <form className="card-form" onSubmit={send}>
        <label>Consulta
          <textarea required maxLength={2000} rows={5} value={question} disabled={busy}
            onChange={event=>setQuestion(event.target.value)} />
        </label>
        <small>{question.length}/2000 caracteres · Hasta 20 consultas por cuenta cada 24 horas</small>
        <div className="toolbar">
          <button type="submit" disabled={busy || !question.trim()}>{attempt?.question === question.trim() ? 'Recuperar respuesta' : 'Consultar'}</button>
          <button type="button" disabled={busy} onClick={()=>{setAttempt(null);setQuestion('');setReply(null);setFailure('');}}>Nueva consulta</button>
        </div>
      </form>
      {busy && <p role="status">Consultando al servicio…</p>}
      {failure && <p role="alert">{failure}</p>}
      {reply && <article aria-live="polite">
        <h2>Respuesta de IA</h2>
        <p className="admin-assistant-answer">{reply.answer}</p>
        <small>Modelo informado por el servidor: {reply.model}</small>
      </article>}
    </section>
  );
}
