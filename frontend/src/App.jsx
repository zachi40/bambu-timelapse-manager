import { useCallback, useEffect, useState } from 'react';
import { api } from './api.js';
import { usePrefs } from './i18n.jsx';
import { Icon, LanguageSwitch, ThemeButton, Field, printerState, usePolling } from './ui.jsx';
import { NotificationBell, ToastStack, useNewNotifications } from './Notifications.jsx';
import Setup from './pages/Setup.jsx';
import Library from './pages/Library.jsx';
import Printers from './pages/Printers.jsx';
import Activity from './pages/Activity.jsx';
import Settings from './pages/Settings.jsx';

const PAGES = [
  { id: 'library', icon: 'library', component: Library },
  { id: 'printers', icon: 'printer', component: Printers },
  { id: 'activity', icon: 'activity', component: Activity },
  { id: 'settings', icon: 'settings', component: Settings },
];

function useHashPage() {
  const read = () => {
    const id = window.location.hash.replace(/^#\/?/, '');
    return PAGES.some((p) => p.id === id) ? id : 'library';
  };
  const [page, setPage] = useState(read);
  useEffect(() => {
    const onChange = () => setPage(read());
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);
  return page;
}

export default function App() {
  const { t } = usePrefs();
  const [state, setState] = useState(null);
  const [failed, setFailed] = useState(false);

  const refresh = useCallback(() => {
    api.get('/api/state').then((s) => { setState(s); setFailed(false); }).catch(() => setFailed(true));
  }, []);

  useEffect(() => {
    refresh();
    window.addEventListener('tlm-logged-out', refresh);
    return () => window.removeEventListener('tlm-logged-out', refresh);
  }, [refresh]);

  if (failed) {
    return (
      <div className="center-page">
        <div className="card login-card">
          <p className="error-text">{t('serverDown')}</p>
          <button type="button" className="btn btn-primary" onClick={refresh}>{t('retry')}</button>
        </div>
      </div>
    );
  }
  if (!state) return <div className="center-page muted">{t('loading')}</div>;
  if (state.setup_required) return <Setup onDone={refresh} />;
  if (!state.user) return <Login onDone={refresh} />;
  return <Shell state={state} onLogout={refresh} />;
}

function TopControls({ bell }) {
  return (
    <div className="row">
      {bell}
      <LanguageSwitch />
      <ThemeButton />
    </div>
  );
}

function Login({ onDone }) {
  const { t } = usePrefs();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api.post('/api/login', { username, password });
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="center-page">
      <form className="card login-card" onSubmit={submit}>
        <div className="spread">
          <div className="brand" style={{ padding: 0 }}>
            <span className="brand-mark"><Icon name="logo" strokeWidth={2} /></span>
            {t('appName')}
          </div>
          <TopControls />
        </div>
        <h1>{t('loginTitle')}</h1>
        <Field label={t('username')}>
          <input className="input" value={username} autoComplete="username" autoFocus required
            onChange={(e) => setUsername(e.target.value)} />
        </Field>
        <Field label={t('password')}>
          <input className="input" type="password" value={password} autoComplete="current-password" required
            onChange={(e) => setPassword(e.target.value)} />
        </Field>
        {error && <p className="error-text" role="alert">{error}</p>}
        <button type="submit" className="btn btn-primary" disabled={busy}>{t('loginButton')}</button>
      </form>
    </div>
  );
}

function Shell({ state, onLogout }) {
  const { t } = usePrefs();
  const page = useHashPage();
  const [printers, reloadPrinters] = usePolling(() => api.get('/api/printers'), 5000);
  const [notifications, reloadNotifications] = usePolling(() => api.get('/api/notifications?limit=40'), 5000);
  const [toasts, dismissToast] = useNewNotifications(notifications);
  const Page = PAGES.find((p) => p.id === page).component;

  const list = printers || [];
  const printing = list.find((p) => printerState(p.status) === 'printing');
  const connected = list.filter((p) => p.status.mqtt_connected).length;

  const logout = async () => {
    await api.post('/api/logout').catch(() => {});
    onLogout();
  };

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark"><Icon name="logo" strokeWidth={2} /></span>
          {t('appName')}
        </div>
        <nav className="nav" aria-label={t('appName')}>
          {PAGES.map((p) => (
            <a key={p.id} href={`#/${p.id}`} aria-current={p.id === page ? 'page' : undefined}>
              <Icon name={p.icon} />
              {t(p.id)}
            </a>
          ))}
        </nav>
        <div className="watch-box">
          <strong>
            <span className={`dot${connected ? ' dot-ok' : ''}`} />
            {list.length === 0 ? t('noPrinters')
              : list.length === 1 ? t('watching1') : t('watchingN', { n: list.length })}
          </strong>
          {list.length > 0 && (
            <span className="muted">
              {printing
                ? t('isPrinting', { name: printing.name, percent: printing.status.percent ?? 0 })
                : t('connectedN', { n: connected, total: list.length })}
            </span>
          )}
        </div>
      </aside>
      <main className="main">
        <Page printers={list} printersLoaded={printers !== null} reloadPrinters={reloadPrinters}
          state={state} onLogout={logout}
          controls={<TopControls bell={<NotificationBell list={notifications} onChanged={reloadNotifications} />} />} />
      </main>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}
