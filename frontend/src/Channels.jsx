import { useEffect, useState } from 'react';
import { api } from './api.js';
import { usePrefs } from './i18n.jsx';
import { Badge, Field, Icon, Modal, Notice, Toggle } from './ui.jsx';

const EVENTS = ['completed', 'failed', 'alert', 'import'];
const EVENT_LABEL = { completed: 'evCompleted', failed: 'evFailed', alert: 'evAlert', import: 'evImport' };

// The editable fields of each channel type (secret ones are kept when left blank).
const TYPE_FIELDS = {
  email: [
    { key: 'host', label: 'smtpHost' },
    { key: 'port', label: 'smtpPort', type: 'number' },
    { key: 'security', label: 'smtpSecurity', type: 'select', options: ['starttls', 'ssl', 'none'] },
    { key: 'username', label: 'smtpUser' },
    { key: 'password', label: 'smtpPassword', secret: true },
    { key: 'mail_from', label: 'mailFrom' },
    { key: 'mail_to', label: 'mailTo', hint: 'mailToHint' },
  ],
  telegram: [
    { key: 'bot_token', label: 'botToken', secret: true },
    { key: 'chat_id', label: 'channelId' },
  ],
  whatsapp: [
    { key: 'access_token', label: 'waToken', secret: true },
    { key: 'phone_number_id', label: 'waPhoneId' },
    { key: 'to', label: 'waTo', hint: 'waToHint' },
  ],
  webhook: [
    { key: 'url', label: 'webhookUrl', wide: true },
    { key: 'method', label: 'webhookMethod', type: 'select', options: ['POST', 'GET', 'PUT', 'PATCH'] },
  ],
};

const DEFAULTS = {
  email: { host: '', port: 587, security: 'starttls', username: '', password: '', mail_from: '', mail_to: '' },
  telegram: { bot_token: '', chat_id: '' },
  whatsapp: { access_token: '', phone_number_id: '', to: '' },
  webhook: { url: '', method: 'POST', headers: [] },
};

const SELECT_LABEL = {
  starttls: 'secStarttls', ssl: 'secSsl', none: 'secNone',
  POST: 'POST', GET: 'GET', PUT: 'PUT', PATCH: 'PATCH',
};

/** A channel's (masked) config turned into a payload the API accepts. */
function stripConfig(config) {
  const out = {};
  for (const [key, value] of Object.entries(config)) {
    if (key.endsWith('_set')) continue;
    if (key === 'headers') out.headers = (value || []).map((h) => ({ name: h.name, value: h.value || '' }));
    else out[key] = value;
  }
  return out;
}

function payloadFor(channel, overrides = {}) {
  return {
    name: channel.name, type: channel.type, config: stripConfig(channel.config),
    events: channel.events, include_video: channel.include_video, enabled: channel.enabled, ...overrides,
  };
}

function ChannelForm({ channel, types, onClose, onSaved }) {
  const { t } = usePrefs();
  const isNew = !channel.id;
  const [type, setType] = useState(channel.type || null);
  const [name, setName] = useState(channel.name || '');
  const [config, setConfig] = useState(channel.config || null);
  const [events, setEvents] = useState(channel.events || ['completed', 'failed']);
  const [includeVideo, setIncludeVideo] = useState(channel.include_video ?? true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [test, setTest] = useState(null);  // {ok, error}

  const pickType = (chosen) => {
    setType(chosen);
    setConfig({ ...DEFAULTS[chosen] });
    if (!name) setName(t(`type${chosen[0].toUpperCase()}${chosen.slice(1)}`));
  };

  const setField = (key) => (value) => { setConfig((c) => ({ ...c, [key]: value })); setTest(null); };
  const toggleEvent = (ev) => setEvents((list) => (list.includes(ev) ? list.filter((e) => e !== ev) : [...list, ev]));

  const body = () => ({
    id: channel.id, name: name.trim(), type, config: stripConfig(config),
    events, include_video: includeVideo, enabled: channel.enabled ?? true,
  });

  const runTest = async () => {
    setBusy(true); setTest(null); setError('');
    try {
      setTest(await api.post('/api/channels/test', body()));
    } catch (err) {
      setTest({ ok: false, error: err.message });
    } finally { setBusy(false); }
  };

  const save = async (e) => {
    e.preventDefault();
    setBusy(true); setError('');
    try {
      const saved = isNew
        ? await api.post('/api/channels', body())
        : await api.put(`/api/channels/${channel.id}`, body());
      onSaved(saved);
    } catch (err) {
      setError(err.message);
    } finally { setBusy(false); }
  };

  return (
    <Modal title={isNew ? t('addChannel') : t('editChannel')} onClose={onClose} wide>
      <form className="stack" onSubmit={save} style={{ gap: 18 }}>
        {isNew && !type && (
          <div className="stack-sm">
            <span className="field-label">{t('selectType')}</span>
            <div className="row">
              {types.map((tp) => (
                <button type="button" key={tp} className="btn btn-outline" onClick={() => pickType(tp)}>
                  {t(`type${tp[0].toUpperCase()}${tp.slice(1)}`)}
                </button>
              ))}
            </div>
          </div>
        )}

        {type && (
          <>
            <div className="form-grid">
              <Field label={t('channelName')}>
                <input className="input" value={name} maxLength={64} required
                  onChange={(e) => setName(e.target.value)} />
              </Field>
              {TYPE_FIELDS[type].map((f) => (
                <Field key={f.key} label={t(f.label)} className={f.wide ? 'field-full' : undefined}
                  hint={f.hint ? t(f.hint)
                  : (f.secret && config[`${f.key}_set`] ? t('secretSaved') : undefined)}>
                  {f.type === 'select' ? (
                    <select className="select" value={config[f.key]} onChange={(e) => setField(f.key)(e.target.value)}>
                      {f.options.map((o) => <option key={o} value={o}>{t(SELECT_LABEL[o])}</option>)}
                    </select>
                  ) : (
                    <input className="input" dir="ltr"
                      type={f.type === 'number' ? 'number' : (f.secret ? 'password' : 'text')}
                      autoComplete="off"
                      placeholder={f.secret && config[`${f.key}_set`] ? '••••••••' : undefined}
                      value={config[f.key] ?? ''} onChange={(e) => setField(f.key)(e.target.value)} />
                  )}
                </Field>
              ))}
            </div>

            {type === 'webhook' && (
              <HeadersEditor headers={config.headers || []} onChange={setField('headers')} />
            )}

            <div className="stack-sm">
              <span className="field-label">{t('sendEvents')}</span>
              {EVENTS.map((ev) => (
                <label key={ev} className="row" style={{ gap: 8, cursor: 'pointer' }}>
                  <input type="checkbox" checked={events.includes(ev)} onChange={() => toggleEvent(ev)} />
                  <span>{t(EVENT_LABEL[ev])}</span>
                </label>
              ))}
            </div>

            <Toggle checked={includeVideo} onChange={(v) => { setIncludeVideo(v); setTest(null); }}
              label={t('includeVideo')} hint={t('includeVideoHint')} />
            {type === 'whatsapp' && <Notice>{t('waNote')}</Notice>}

            {test && (test.ok
              ? <Notice tone="ok">{t('testOk')}</Notice>
              : <Notice tone="error">{t('testFailed', { error: test.error || '' })}</Notice>)}
            {error && <p className="error-text" role="alert">{error}</p>}

            <div className="row card-divider" style={{ justifyContent: 'space-between' }}>
              <button type="button" className="btn btn-outline" onClick={runTest} disabled={busy}>
                {busy ? t('testing') : t('testChannel')}
              </button>
              <div className="row">
                <button type="button" className="btn btn-outline" onClick={onClose}>{t('cancel')}</button>
                <button type="submit" className="btn btn-primary" disabled={busy || events.length === 0}>
                  {t('saveChannel')}
                </button>
              </div>
            </div>
          </>
        )}
      </form>
    </Modal>
  );
}

function HeadersEditor({ headers, onChange }) {
  const { t } = usePrefs();
  const set = (i, key, value) => onChange(headers.map((h, j) => (j === i ? { ...h, [key]: value } : h)));
  const add = () => onChange([...headers, { name: '', value: '' }]);
  const remove = (i) => onChange(headers.filter((_, j) => j !== i));
  return (
    <div className="stack-sm">
      <span className="field-label">{t('webhookHeaders')}</span>
      {headers.map((h, i) => (
        <div key={i} className="row" style={{ gap: 8 }}>
          <input className="input" dir="ltr" placeholder={t('headerName')} value={h.name}
            style={{ flex: 1 }} onChange={(e) => set(i, 'name', e.target.value)} />
          <input className="input" dir="ltr" placeholder={h.value_set ? '••••••••' : t('headerValue')}
            value={h.value || ''} style={{ flex: 2 }} onChange={(e) => set(i, 'value', e.target.value)} />
          <button type="button" className="btn btn-icon btn-outline" aria-label={t('remove')}
            onClick={() => remove(i)}><Icon name="close" /></button>
        </div>
      ))}
      <button type="button" className="btn btn-outline btn-sm" onClick={add}>
        <Icon name="plus" />{t('addHeader')}
      </button>
    </div>
  );
}

export default function Channels() {
  const { t } = usePrefs();
  const [data, setData] = useState(null);   // {channels, event_types, channel_types}
  const [editing, setEditing] = useState(null);  // channel object or {} for new
  const [error, setError] = useState('');

  const load = () => api.get('/api/channels').then(setData).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  const toggleEnabled = async (channel, enabled) => {
    setError('');
    try {
      await api.put(`/api/channels/${channel.id}`, payloadFor(channel, { enabled }));
      load();
    } catch (err) { setError(err.message); }
  };

  const remove = async (channel) => {
    if (!window.confirm(t('removeChannelConfirm'))) return;
    await api.del(`/api/channels/${channel.id}`).catch((e) => setError(e.message));
    load();
  };

  return (
    <section className="card stack">
      <div className="spread">
        <div className="stack-sm">
          <h2>{t('channels')}</h2>
          <p className="muted">{t('channelsText')}</p>
        </div>
        <button type="button" className="btn btn-primary" onClick={() => setEditing({})}>
          <Icon name="plus" />{t('addChannel')}
        </button>
      </div>

      {data && data.channels.length === 0 && <p className="muted">{t('noChannels')}</p>}

      {data && data.channels.length > 0 && (
        <ul className="channel-list">
          {data.channels.map((ch) => (
            <li key={ch.id} className="channel-row">
              <div className="channel-info">
                <div className="row" style={{ gap: 8 }}>
                  <strong>{ch.name}</strong>
                  <Badge tone="neutral">{t(`type${ch.type[0].toUpperCase()}${ch.type.slice(1)}`)}</Badge>
                  {ch.include_video && <Badge tone="ok">{t('videoBadge')}</Badge>}
                </div>
                <span className="field-hint">
                  {ch.events.length
                    ? ch.events.map((e) => t(EVENT_LABEL[e])).join(' · ')
                    : t('noEventsChosen')}
                </span>
              </div>
              <div className="row" style={{ gap: 8 }}>
                <Toggle checked={ch.enabled} onChange={(v) => toggleEnabled(ch, v)} label={t('enabled')} />
                <button type="button" className="btn btn-outline btn-sm" onClick={() => setEditing(ch)}>{t('edit')}</button>
                <button type="button" className="btn btn-danger btn-sm" onClick={() => remove(ch)}>{t('remove')}</button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {error && <span className="error-text" role="alert">{error}</span>}

      {editing && (
        <ChannelForm channel={editing} types={data?.channel_types || []}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); load(); }} />
      )}
    </section>
  );
}
