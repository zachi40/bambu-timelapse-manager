import { useEffect, useMemo, useState } from 'react';
import { api, query } from '../api.js';
import { usePrefs } from '../i18n.jsx';
import { Badge, Field, Icon, Modal, formatBytes, formatDate, formatDuration } from '../ui.jsx';

const PAGE_SIZE = 60;
const NO_FILTERS = { q: '', printer: '', result: '', date_from: '', date_to: '' };
const RESULT_TONES = { completed: 'ok', failed: 'warn', cancelled: 'neutral', imported: 'accent' };

export default function Library({ printers, controls }) {
  const { t, lang } = usePrefs();
  const [filters, setFilters] = useState(NO_FILTERS);
  const [search, setSearch] = useState('');   // typed text; goes into filters.q after a short pause
  const [sort, setSort] = useState('newest');
  const [limit, setLimit] = useState(PAGE_SIZE);
  const [data, setData] = useState(null);
  const [selected, setSelected] = useState(() => new Map());  // id -> video
  const [playing, setPlaying] = useState(null);
  const [version, setVersion] = useState(0);  // bump to load again

  useEffect(() => {
    const timer = setTimeout(() => setFilters((f) => (f.q === search ? f : { ...f, q: search })), 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let alive = true;
    api.get(`/api/videos${query({ ...filters, sort, limit })}`)
      .then((d) => { if (alive) setData(d); })
      .catch(() => {});
    return () => { alive = false; };
  }, [filters, sort, limit, version]);

  // New videos show up without a reload.
  useEffect(() => {
    const timer = setInterval(() => setVersion((v) => v + 1), 15000);
    return () => clearInterval(timer);
  }, []);

  const set = (key) => (e) => { setLimit(PAGE_SIZE); setFilters((f) => ({ ...f, [key]: e.target.value })); };
  const filtered = Object.values(filters).some(Boolean);
  const clear = () => { setSearch(''); setFilters(NO_FILTERS); setLimit(PAGE_SIZE); };

  const toggle = (video) => setSelected((old) => {
    const next = new Map(old);
    if (!next.delete(video.id)) next.set(video.id, video);
    return next;
  });
  const selectedBytes = useMemo(
    () => [...selected.values()].reduce((sum, v) => sum + v.size, 0), [selected]);

  const printerNames = useMemo(() => {
    const names = new Set(printers.map((p) => p.name));
    (data?.videos || []).forEach((v) => names.add(v.printer));
    return [...names].sort();
  }, [printers, data]);

  const remove = async (videos) => {
    const text = videos.length === 1 ? t('deleteVideoConfirm') : t('deleteSelectedConfirm', { n: videos.length });
    if (!window.confirm(text)) return;
    for (const video of videos) await api.del(`/api/videos/${video.id}`).catch(() => {});
    setSelected((old) => {
      const next = new Map(old);
      videos.forEach((v) => next.delete(v.id));
      return next;
    });
    setPlaying(null);
    setVersion((v) => v + 1);
  };

  const videos = data?.videos || [];

  return (
    <>
      <header className="page-head">
        <div className="page-title">
          <h1>{t('library')}</h1>
          {data && <span className="muted">{t('videosCount', { shown: data.matching, total: data.total })}</span>}
        </div>
        {controls}
      </header>

      <section className="card filters" aria-label={t('library')}>
        <div className="filter-grid">
          <div className="field field-wide">
            <label className="field-label" htmlFor="video-search">{t('modelName')}</label>
            <span className="input-search">
              <Icon name="search" />
              <input id="video-search" type="search" value={search} placeholder={t('searchPlaceholder')}
                onChange={(e) => { setLimit(PAGE_SIZE); setSearch(e.target.value); }} />
            </span>
          </div>
          <Field label={t('printer')}>
            <select className="select" value={filters.printer} onChange={set('printer')}>
              <option value="">{t('allPrinters')}</option>
              {printerNames.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
          </Field>
          <Field label={t('from')}>
            <input className="input" type="date" value={filters.date_from} max={filters.date_to || undefined}
              onChange={set('date_from')} />
          </Field>
          <Field label={t('to')}>
            <input className="input" type="date" value={filters.date_to} min={filters.date_from || undefined}
              onChange={set('date_to')} />
          </Field>
          <Field label={t('result')}>
            <select className="select" value={filters.result} onChange={set('result')}>
              <option value="">{t('allResults')}</option>
              {Object.keys(RESULT_TONES).map((r) => <option key={r} value={r}>{t(r)}</option>)}
            </select>
          </Field>
          <Field label={t('sortBy')}>
            <select className="select" value={sort} onChange={(e) => setSort(e.target.value)}>
              <option value="newest">{t('sortNewest')}</option>
              <option value="oldest">{t('sortOldest')}</option>
              <option value="largest">{t('sortLargest')}</option>
              <option value="name">{t('sortName')}</option>
            </select>
          </Field>
        </div>
        <div className="spread card-divider">
          <div className="row">
            {filtered && <button type="button" className="btn btn-ghost btn-sm" onClick={clear}>{t('clearFilters')}</button>}
            {selected.size > 0 && (
              <>
                <span className="muted">{t('selectedInfo', { n: selected.size, size: formatBytes(selectedBytes) })}</span>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => setSelected(new Map())}>
                  {t('clearSelection')}
                </button>
              </>
            )}
          </div>
          <div className="row">
            {selected.size > 0 ? (
              <>
                <button type="button" className="btn btn-danger" onClick={() => remove([...selected.values()])}>
                  <Icon name="trash" />{t('deleteSelected')}
                </button>
                <a className="btn btn-primary" href={`/api/videos/zip?ids=${[...selected.keys()].join(',')}`}>
                  <Icon name="download" strokeWidth={2} />{t('downloadSelected')}
                </a>
              </>
            ) : data?.matching > 0 && (
              <a className="btn btn-outline" href={`/api/videos/zip${query(filters)}`}>
                <Icon name="download" strokeWidth={2} />{t('downloadAll', { n: data.matching })}
              </a>
            )}
          </div>
        </div>
      </section>

      {data && videos.length === 0 && (
        <div className="card empty">
          <h2>{filtered ? t('emptyFiltered') : t('emptyLibrary')}</h2>
          {!filtered && <p>{t('emptyLibraryText')}</p>}
        </div>
      )}

      <section className="video-grid">
        {videos.map((video) => {
          const isSelected = selected.has(video.id);
          return (
            <article key={video.id} className={`video-card${isSelected ? ' is-selected' : ''}`}>
              <div className="thumb">
                <button type="button" className="thumb-open" aria-label={t('play', { name: video.print_name })}
                  onClick={() => setPlaying(video)}>
                  <img src={`/api/videos/${video.id}/thumb`} alt="" loading="lazy"
                    onError={(e) => { e.currentTarget.style.visibility = 'hidden'; }} />
                  <span className="thumb-play"><Icon name="play" size={22} strokeWidth={2} /></span>
                </button>
                {video.duration != null && <span className="thumb-length">{formatDuration(video.duration)}</span>}
                <button type="button" className="thumb-select" aria-pressed={isSelected}
                  aria-label={t(isSelected ? 'deselect' : 'select', { name: video.print_name })}
                  onClick={() => toggle(video)}>
                  {isSelected && <Icon name="check" strokeWidth={2.6} />}
                </button>
              </div>
              <div className="video-body">
                <h2 className="video-name">{video.print_name}</h2>
                <div className="video-meta">
                  <strong>{video.printer}</strong>
                  <span>{formatDate(video.finished_at, lang)}</span>
                  <span>{formatBytes(video.size)}</span>
                </div>
                <div className="video-foot">
                  <Badge tone={RESULT_TONES[video.result] || 'neutral'}>{t(video.result)}</Badge>
                  <a className="btn btn-icon btn-ghost" href={`/api/videos/${video.id}/file?download=1`}
                    aria-label={`${t('download')} ${video.print_name}`} title={t('download')}>
                    <Icon name="download" size={20} strokeWidth={2} />
                  </a>
                </div>
              </div>
            </article>
          );
        })}
      </section>

      {data && data.matching > videos.length && (
        <div className="row" style={{ justifyContent: 'center' }}>
          <button type="button" className="btn btn-outline" onClick={() => setLimit((n) => n + PAGE_SIZE)}>
            {t('loadMore')}
          </button>
        </div>
      )}

      {playing && (
        <Modal title={playing.print_name} wide onClose={() => setPlaying(null)}>
          <video className="player" src={`/api/videos/${playing.id}/file`} controls autoPlay loop />
          <div className="spread">
            <div className="video-meta">
              <strong>{playing.printer}</strong>
              <span>{formatDate(playing.finished_at, lang)}</span>
              <span>{formatBytes(playing.size)}</span>
              <Badge tone={RESULT_TONES[playing.result] || 'neutral'}>{t(playing.result)}</Badge>
            </div>
            <div className="row">
              <button type="button" className="btn btn-danger" onClick={() => remove([playing])}>
                <Icon name="trash" />{t('deleteVideo')}
              </button>
              <a className="btn btn-primary" href={`/api/videos/${playing.id}/file?download=1`}>
                <Icon name="download" strokeWidth={2} />{t('download')}
              </a>
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}
