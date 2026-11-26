import { useEffect, useState } from 'react';
import { api, query } from '../api.js';
import { usePrefs } from '../i18n.jsx';
import { Badge, Field, Icon, Toggle, formatDate, usePolling } from '../ui.jsx';

const LEVEL_TONES = { info: 'neutral', warning: 'warn', error: 'warn', critical: 'warn' };

export default function Activity({ printers, controls }) {
  const { t, lang } = usePrefs();
  const [printer, setPrinter] = useState('');
  const [problems, setProblems] = useState(false);
  const [search, setSearch] = useState('');
  const [settings, setSettings] = useState(null);

  // The log of the watcher task, refreshed every few seconds.
  const [rows] = usePolling(
    () => api.get(`/api/activity${query({ printer, problems: problems ? 1 : '', q: search, limit: 300 })}`),
    4000, [printer, problems, search]);

  useEffect(() => { api.get('/api/settings').then(setSettings).catch(() => {}); }, []);

  return (
    <>
      <header className="page-head">
        <h1>{t('activityTitle')}</h1>
        {controls}
      </header>

      {settings && (
        <section className="card spread">
          <div className="stack-sm">
            <h2>{t('currentOptions')}</h2>
            <div className="chips">
              <Badge tone="accent">{settings.save_all_events ? t('allEvents') : t('onlyCompleted')}</Badge>
              <Badge tone={settings.delete_from_printer ? 'warn' : 'accent'}>
                {settings.delete_from_printer ? t('deleteOnPrinter') : t('keepOnPrinter')}
              </Badge>
              <Badge tone="accent">{settings.convert ? t('optConvertOn') : t('optConvertOff')}</Badge>
            </div>
          </div>
          <a className="btn btn-outline" href="#/settings"><Icon name="settings" />{t('changeOptions')}</a>
        </section>
      )}

      <section className="card filters">
        <div className="filter-grid">
          <div className="field field-wide">
            <label className="field-label" htmlFor="log-search">{t('searchLog')}</label>
            <span className="input-search">
              <Icon name="search" />
              <input id="log-search" type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
            </span>
          </div>
          <Field label={t('printer')}>
            <select className="select" value={printer} onChange={(e) => setPrinter(e.target.value)}>
              <option value="">{t('allPrinters')}</option>
              {printers.map((p) => <option key={p.id} value={p.name}>{p.name}</option>)}
            </select>
          </Field>
          <div style={{ flex: '1 1 220px', minHeight: 44, display: 'flex', alignItems: 'center' }}>
            <Toggle checked={problems} onChange={setProblems} label={t('onlyProblems')} />
          </div>
        </div>
      </section>

      <div className="table-box">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">{t('time')}</th>
              <th scope="col">{t('printer')}</th>
              <th scope="col">{t('level')}</th>
              <th scope="col">{t('message')}</th>
            </tr>
          </thead>
          <tbody>
            {(rows || []).map((row) => (
              <tr key={row.id}>
                <td className="cell-time">{formatDate(row.ts, lang, true)}</td>
                <td>{row.printer || <span className="muted">{t('general')}</span>}</td>
                <td><Badge tone={LEVEL_TONES[row.level] || 'neutral'}>{t(row.level)}</Badge></td>
                <td className="cell-message" dir="ltr" style={{ textAlign: 'start' }}>{row.message}</td>
              </tr>
            ))}
            {rows && rows.length === 0 && (
              <tr><td colSpan={4} className="muted" style={{ textAlign: 'center', padding: 32 }}>{t('noActivity')}</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
