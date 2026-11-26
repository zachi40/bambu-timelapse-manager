import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { usePrefs } from '../i18n.jsx';
import { Field, Icon, LanguageSwitch, ThemeButton } from '../ui.jsx';
import { ProbeResult } from './Printers.jsx';
import { WatchToggles } from './Settings.jsx';

const STEPS = ['Account', 'Printers', 'Rules', 'Finish'];

export default function Setup({ onDone }) {
  const { t } = usePrefs();
  const [step, setStep] = useState(0);
  const [account, setAccount] = useState({ username: '', password: '', again: '' });
  const [printers, setPrinters] = useState([]);
  const [draft, setDraft] = useState({ name: '', ip: '', access_code: '' });
  const [settings, setSettings] = useState(null);
  const [videosDir, setVideosDir] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get('/api/setup/defaults').then((d) => {
      setSettings(d.settings);
      setVideosDir(d.videos_dir);
      setPrinters(d.printers.map((p) => ({ ...p, access_code: '' })));
    }).catch((e) => setError(e.message));
  }, []);

  // Printers in the list are found by name (names are unique), so a result
  // lands on the right row even if another printer was removed meanwhile.
  const patchPrinter = (name, changes) =>
    setPrinters((list) => list.map((p) => (p.name === name ? { ...p, ...changes } : p)));

  const testPrinter = async (p) => {
    patchPrinter(p.name, { testing: true });
    try {
      const probe = await api.post('/api/printers/test',
        { ip: p.ip, access_code: p.access_code, from_config: Boolean(p.from_config) });
      patchPrinter(p.name, { testing: false, probe, model: probe.model || p.model });
    } catch (err) {
      patchPrinter(p.name, { testing: false, probe: { mqtt: false, ftp: false, mqtt_error: err.message } });
    }
  };

  const addDraft = (e) => {
    e.preventDefault();
    const name = draft.name.trim();
    if (printers.some((p) => p.name === name)) return;
    const added = { ...draft, name, ip: draft.ip.trim() };
    setPrinters((list) => [...list, added]);
    setDraft({ name: '', ip: '', access_code: '' });
    // Check the new printer right away: connection, USB and internal storage.
    testPrinter(added);
  };

  const accountError = account.password.length < 8 ? t('passwordShort')
    : account.password !== account.again ? t('passwordMismatch') : '';

  const next = (e) => {
    e?.preventDefault();
    setError('');
    if (step === 0 && accountError) { setError(accountError); return; }
    setStep((s) => s + 1);
  };

  const finish = async () => {
    setBusy(true);
    setError('');
    try {
      await api.post('/api/setup', {
        username: account.username,
        password: account.password,
        settings,
        printers: printers.map(({ name, ip, access_code, from_config, model }) =>
          ({ name, ip, access_code, from_config: Boolean(from_config), model })),
      });
      onDone();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  const setOption = (key) => (value) => setSettings((s) => ({ ...s, [key]: value }));

  return (
    <div className="center-page">
      <div className="center-inner">
        <header className="spread">
          <div className="row">
            <div className="brand" style={{ padding: 0 }}>
              <span className="brand-mark"><Icon name="logo" strokeWidth={2} /></span>
              {t('appName')}
            </div>
            <span className="muted">{t('setupTitle')}</span>
          </div>
          <div className="row"><LanguageSwitch /><ThemeButton /></div>
        </header>

        <div className="setup-body">
          <ol className="card steps">
            {STEPS.map((name, i) => (
              <li key={name} aria-current={i === step ? 'step' : undefined} className={i < step ? 'is-done' : ''}>
                <span className="step-num">{i < step ? <Icon name="check" size={16} strokeWidth={2.6} /> : i + 1}</span>
                <span className="step-text">
                  <strong>{t(`step${name}`)}</strong>
                  <span>{t(`step${name}Hint`)}</span>
                </span>
              </li>
            ))}
          </ol>

          <main className="card setup-panel">
            <span className="field-label">{t('stepOf', { n: step + 1, total: STEPS.length })}</span>

            {step === 0 && (
              <form className="stack" onSubmit={next} id="step-form">
                <div className="stack-sm"><h1>{t('accountTitle')}</h1><p className="muted">{t('accountText')}</p></div>
                <div className="form-grid">
                  <Field label={t('username')}>
                    <input className="input" value={account.username} required autoFocus autoComplete="username"
                      onChange={(e) => setAccount({ ...account, username: e.target.value })} />
                  </Field>
                  <Field label={t('password')}>
                    <input className="input" type="password" value={account.password} required autoComplete="new-password"
                      onChange={(e) => setAccount({ ...account, password: e.target.value })} />
                  </Field>
                  <Field label={t('passwordAgain')}>
                    <input className="input" type="password" value={account.again} required autoComplete="new-password"
                      onChange={(e) => setAccount({ ...account, again: e.target.value })} />
                  </Field>
                </div>
              </form>
            )}

            {step === 1 && (
              <div className="stack">
                <div className="stack-sm"><h1>{t('printersTitle')}</h1><p className="muted">{t('printersText')}</p></div>
                <form className="form-grid" onSubmit={addDraft}>
                  <Field label={t('printerName')}>
                    <input className="input" value={draft.name} required placeholder={t('printerNamePlaceholder')}
                      onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
                  </Field>
                  <Field label={t('ipAddress')}>
                    <input className="input" value={draft.ip} required placeholder="192.168.1.20" dir="ltr"
                      onChange={(e) => setDraft({ ...draft, ip: e.target.value })} />
                  </Field>
                  <Field label={t('accessCode')}>
                    <input className="input" type="password" value={draft.access_code} required autoComplete="off" dir="ltr"
                      onChange={(e) => setDraft({ ...draft, access_code: e.target.value })} />
                  </Field>
                  <button type="submit" className="btn btn-accent"><Icon name="plus" strokeWidth={2.2} />{t('addToList')}</button>
                </form>

                <div className="stack-sm">
                  <h2 style={{ fontSize: 14 }}>{t('addedPrinters')}</h2>
                  {printers.length === 0 && <p className="muted">{t('noPrintersAdded')}</p>}
                  {printers.map((p, i) => (
                    <div key={p.name} className={`printer-row${p.probe && !(p.probe.mqtt && p.probe.ftp) ? ' has-problem' : ''}`}>
                      <div className="spread">
                        <div>
                          <strong className="wrap-anywhere">{p.name}</strong>
                          <div className="muted" style={{ fontSize: 13 }}>
                            <span dir="ltr">{[p.model, p.ip].filter(Boolean).join(', ')}</span>
                            {p.from_config && <> · {t('fromConfig')}</>}
                          </div>
                        </div>
                        <div className="row">
                          <button type="button" className="btn btn-outline btn-sm" disabled={p.testing} onClick={() => testPrinter(p)}>
                            {p.testing ? t('testing') : t('test')}
                          </button>
                          <button type="button" className="btn btn-danger btn-sm"
                            onClick={() => setPrinters((list) => list.filter((_, j) => j !== i))}>
                            {t('remove')}
                          </button>
                        </div>
                      </div>
                      <ProbeResult probe={p.probe} />
                    </div>
                  ))}
                </div>
              </div>
            )}

            {step === 2 && settings && (
              <div className="stack" style={{ gap: 20 }}>
                <div className="stack-sm"><h1>{t('rulesTitle')}</h1><p className="muted">{t('rulesText')}</p></div>
                <WatchToggles settings={settings} set={setOption} />
                <div className="stack-sm card-divider">
                  <h2>{t('storageTitle')}</h2>
                  <p className="muted">{t('storageText', { dir: videosDir })}</p>
                </div>
              </div>
            )}

            {step === 3 && settings && (
              <div className="stack">
                <div className="stack-sm"><h1>{t('finishTitle')}</h1><p className="muted">{t('finishText')}</p></div>
                <dl className="summary">
                  <dt>{t('summaryUser')}</dt><dd>{account.username}</dd>
                  <dt>{t('summaryPrinters')}</dt>
                  <dd>{printers.length ? printers.map((p) => p.name).join(', ') : t('noPrinters')}</dd>
                  <dt>{t('summarySaving')}</dt><dd>{settings.save_all_events ? t('allEvents') : t('onlyCompleted')}</dd>
                  <dt>{t('summaryOnPrinter')}</dt>
                  <dd>{settings.delete_from_printer ? t('deleteOnPrinter') : t('keepOnPrinter')}</dd>
                </dl>
              </div>
            )}

            {error && <p className="error-text" role="alert">{error}</p>}

            <div className="spread card-divider">
              <button type="button" className="btn btn-outline" disabled={step === 0 || busy} onClick={() => { setError(''); setStep(step - 1); }}>
                {t('back')}
              </button>
              {step === 0 && <button type="submit" form="step-form" className="btn btn-primary">{t('next')}</button>}
              {(step === 1 || step === 2) && <button type="button" className="btn btn-primary" onClick={next}>{t('next')}</button>}
              {step === 3 && (
                <button type="button" className="btn btn-primary" disabled={busy} onClick={finish}>{t('startWatching')}</button>
              )}
            </div>
          </main>
        </div>
      </div>
    </div>
  );
}
