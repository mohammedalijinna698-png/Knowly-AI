export default function StatCard({
  label,
  value,
  meta,
  icon: Icon,
  accentBg = 'var(--brand-gradient-soft)',
  accentColor = 'var(--brand-indigo)',
}) {
  return (
    <div className="card card-interactive stat-card">
      <div>
        <div className="stat-label">{label}</div>
        <div className="stat-value">{value}</div>
        {meta && <div className="stat-meta">{meta}</div>}
      </div>
      {Icon && (
        <div
          className="stat-icon-box"
          style={{ background: accentBg, color: accentColor }}
        >
          <Icon size={21} />
        </div>
      )}
    </div>
  );
}
