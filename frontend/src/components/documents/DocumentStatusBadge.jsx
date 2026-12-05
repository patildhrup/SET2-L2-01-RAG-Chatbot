import Badge from '../ui/Badge';

const config = {
  uploaded: { tone: 'blue', label: 'Uploaded', dot: true },
  processing: { tone: 'amber', label: 'Processing', dot: true },
  completed: { tone: 'green', label: 'Ready', dot: true },
  failed: { tone: 'rose', label: 'Failed', dot: true },
};

export default function DocumentStatusBadge({ status }) {
  const item = config[status] || { tone: 'slate', label: status || 'Unknown', dot: true };
  return <Badge tone={item.tone} dot={item.dot}>{item.label}</Badge>;
}
