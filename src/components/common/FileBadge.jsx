import { FileText, FileSpreadsheet, FileType } from 'lucide-react';

export default function FileBadge({ type }) {
  const normalized = (type || 'TXT').toUpperCase();
  const cls = normalized.toLowerCase();

  const Icon =
    normalized === 'PDF'
      ? FileText
      : normalized === 'DOCX' || normalized === 'XLSX' || normalized === 'CSV'
      ? FileSpreadsheet
      : FileType;

  return (
    <span className={`file-badge ${cls}`}>
      <Icon size={12} />
      {normalized}
    </span>
  );
}
