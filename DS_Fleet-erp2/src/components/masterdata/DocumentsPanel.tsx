import { useEffect, useState, useMemo } from 'react';
import { Plus, FileText, Calendar, AlertTriangle, ExternalLink, Trash2, Edit2 } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatDate } from '@/lib/format';
import {
  masterdataApi,
  extractResults,
  type Document,
  type DocumentType,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

interface DocumentsPanelProps {
  entityType: 'vehicle' | 'driver' | 'customer' | 'vendor' | 'contract' | 'incident';
  entityId: string;
  companyId?: string;
}

export function DocumentsPanel({ entityType, entityId, companyId }: DocumentsPanelProps) {
  const { can, user } = useAuth();
  const toast = useToast();
  const [documents, setDocuments] = useState<Document[]>([]);
  const [docTypes, setDocTypes] = useState<DocumentType[]>([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingDoc, setEditingDoc] = useState<Document | null>(null);
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [initialSnapshot, setInitialSnapshot] = useState<string>('');

  // Form state
  const [formData, setFormData] = useState({
    document_type: '',
    document_no: '',
    issue_date: '',
    expiry_date: '',
    file_name: '',
    file_url: '',
  });

  const effectiveCompanyId = companyId || user?.companies[0]?.id || '';

  const loadData = async (_signal?: AbortSignal) => {
    setLoading(true);
    try {
      const [docsRes, typesRes] = await Promise.all([
        masterdataApi.documents.list({ entity_type: entityType, entity_id: entityId }),
        masterdataApi.documentTypes.list({ page_size: 200 }),
      ]);
      setDocuments(extractResults(docsRes));
      setDocTypes(extractResults(typesRes));
    } catch {
      // ignore aborts or background errors
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const ctrl = new AbortController();
    void loadData(ctrl.signal);
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entityType, entityId]);

  const openAddModal = () => {
    setEditingDoc(null);
    const initial = {
      document_type: docTypes[0]?.id || '',
      document_no: '',
      issue_date: '',
      expiry_date: '',
      file_name: '',
      file_url: '',
    };
    setFormData(initial);
    setInitialSnapshot(JSON.stringify(initial));
    setErrors({});
    setModalOpen(true);
  };

  const openEditModal = (doc: Document) => {
    setEditingDoc(doc);
    const initial = {
      document_type: doc.document_type,
      document_no: doc.document_no || '',
      issue_date: doc.issue_date || '',
      expiry_date: doc.expiry_date || '',
      file_name: doc.file_name || '',
      file_url: doc.file_url || '',
    };
    setFormData(initial);
    setInitialSnapshot(JSON.stringify(initial));
    setErrors({});
    setModalOpen(true);
  };

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    return JSON.stringify(formData) !== initialSnapshot;
  }, [formData, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    setModalOpen(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const newErrors: Record<string, string> = {};
    if (!formData.document_type) newErrors.document_type = 'Select document type';

    const selectedType = docTypes.find((t) => t.id === formData.document_type);
    if (selectedType?.requires_expiry && !formData.expiry_date) {
      newErrors.expiry_date = 'Expiry date is required for this document type';
    }

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSaving(true);
    setErrors({});

    try {
      if (editingDoc) {
        await masterdataApi.documents.update(editingDoc.id, {
          document_type: formData.document_type,
          document_no: formData.document_no || null,
          issue_date: formData.issue_date || null,
          expiry_date: formData.expiry_date || null,
          file_name: formData.file_name || null,
          file_url: formData.file_url || null,
        });
        toast({ type: 'success', title: 'Document updated successfully' });
      } else {
        await masterdataApi.documents.create({
          company: effectiveCompanyId,
          entity_type: entityType,
          entity_id: entityId,
          document_type: formData.document_type,
          document_no: formData.document_no || null,
          issue_date: formData.issue_date || null,
          expiry_date: formData.expiry_date || null,
          file_name: formData.file_name || null,
          file_url: formData.file_url || null,
        });
        toast({ type: 'success', title: 'Document recorded successfully' });
      }
      setModalOpen(false);
      void loadData();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setErrors(fieldErrors);
      } else {
        toast({
          type: 'error',
          title: editingDoc ? 'Failed to update document' : 'Failed to create document',
          description: err instanceof Error ? err.message : 'Please check your inputs.',
        });
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (doc: Document) => {
    if (!window.confirm(`Are you sure you want to delete this document (${doc.document_type_name})?`)) {
      return;
    }
    try {
      await masterdataApi.documents.delete(doc.id);
      toast({ type: 'success', title: 'Document removed' });
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not delete document',
        description: err instanceof Error ? err.message : 'Action failed',
      });
    }
  };

  const getExpiryStatus = (doc: Document) => {
    if (!doc.expiry_date) return null;
    const docType = docTypes.find((t) => t.id === doc.document_type || t.code === doc.document_type_code);
    const alertDays = docType?.alert_days_before ?? 30;

    const expiryTime = new Date(doc.expiry_date).getTime();
    const nowTime = new Date().setHours(0, 0, 0, 0);
    const diffDays = Math.ceil((expiryTime - nowTime) / (1000 * 60 * 60 * 24));

    if (diffDays < 0) {
      return <Badge tone="danger">Expired ({Math.abs(diffDays)}d ago)</Badge>;
    }
    if (diffDays <= alertDays) {
      return (
        <Badge tone="warning" className="gap-1">
          <AlertTriangle size={11} className="inline" />
          Expiring Soon ({diffDays}d)
        </Badge>
      );
    }
    return <Badge tone="neutral">Valid ({diffDays}d left)</Badge>;
  };

  return (
    <Card className="overflow-hidden">
      <CardHeader
        title="Documents & Compliance"
        subtitle="Official permits, certificates, licenses, and insurance records."
        action={
          can('documents:write') ? (
            <Button variant="outline" size="sm" icon={Plus} onClick={openAddModal}>
              Add Document
            </Button>
          ) : undefined
        }
      />
      <CardBody className="p-0">
        {loading ? (
          <div className="p-6 text-center text-xs text-slate-400">Loading documents...</div>
        ) : documents.length === 0 ? (
          <div className="p-8 text-center">
            <FileText className="mx-auto h-8 w-8 text-slate-300" strokeWidth={1.5} />
            <p className="mt-2 text-sm font-medium text-slate-700">No documents on file</p>
            <p className="mt-1 text-xs text-slate-400">
              Attach permits, insurance policies, or registration documents.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {documents.map((doc) => (
              <div key={doc.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between hover:bg-slate-50/60 transition-colors">
                <div className="flex items-start gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
                    <FileText size={17} />
                  </span>
                  <div>
                    <div className="flex items-center gap-2">
                      <p className="text-sm font-semibold text-brand-950">
                        {doc.document_type_name || doc.document_type_code}
                      </p>
                      {getExpiryStatus(doc)}
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Doc #: <span className="font-mono font-medium text-slate-700">{doc.document_no || '—'}</span>
                      {doc.file_name && <span className="ml-2 text-slate-400">({doc.file_name})</span>}
                    </p>
                    <div className="mt-1 flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
                      {doc.issue_date && <span>Issued: {formatDate(doc.issue_date, 'short')}</span>}
                      {doc.expiry_date && (
                        <span className="flex items-center gap-1">
                          <Calendar size={11} /> Expiry: {formatDate(doc.expiry_date, 'short')}
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2 self-end sm:self-center">
                  {doc.file_url && (
                    <a
                      href={doc.file_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-brand-700 hover:bg-brand-50"
                      title={doc.file_url}
                    >
                      <ExternalLink size={13} />
                      View File
                    </a>
                  )}
                  {can('documents:write') && (
                    <>
                      <Button
                        variant="ghost"
                        size="xs"
                        icon={Edit2}
                        onClick={() => openEditModal(doc)}
                        title="Edit metadata"
                      />
                      <Button
                        variant="ghost"
                        size="xs"
                        icon={Trash2}
                        onClick={() => handleDelete(doc)}
                        className="text-rose-600 hover:text-rose-700 hover:bg-rose-50"
                        title="Delete document"
                      />
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </CardBody>

      <Modal
        open={modalOpen}
        onClose={handleCancel}
        dirty={isDirty}
        title={editingDoc ? 'Edit Document Metadata' : 'Add Document'}
        subtitle="Attach document references and expiry compliance alerts."
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Document Type" required error={errors.document_type}>
            <Select
              value={formData.document_type}
              onChange={(e) => setFormData({ ...formData, document_type: e.target.value })}
              options={docTypes
                .filter((t) => !t.applies_to || t.applies_to === entityType)
                .map((t) => ({
                  label: `${t.name} (${t.code})${t.requires_expiry ? ' *Requires Expiry' : ''}`,
                  value: t.id,
                }))}
              placeholder="Select document type"
            />
          </Field>

          <Field label="Document Number" error={errors.document_no}>
            <Input
              value={formData.document_no}
              onChange={(e) => setFormData({ ...formData, document_no: e.target.value })}
              placeholder="e.g. POL-892348 or LIC-1002"
            />
          </Field>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Issue Date" error={errors.issue_date}>
              <Input
                type="date"
                value={formData.issue_date}
                onChange={(e) => setFormData({ ...formData, issue_date: e.target.value })}
              />
            </Field>

            <Field label="Expiry Date" error={errors.expiry_date}>
              <Input
                type="date"
                value={formData.expiry_date}
                onChange={(e) => setFormData({ ...formData, expiry_date: e.target.value })}
              />
            </Field>
          </div>

          <Field label="File Name (Display)" error={errors.file_name}>
            <Input
              value={formData.file_name}
              onChange={(e) => setFormData({ ...formData, file_name: e.target.value })}
              placeholder="e.g. Registration_Book_2026.pdf"
            />
          </Field>

          <Field label="File URL / Cloud Link" error={errors.file_url}>
            <Input
              value={formData.file_url}
              onChange={(e) => setFormData({ ...formData, file_url: e.target.value })}
              placeholder="https://... or share link"
            />
          </Field>

          <div className="mt-6 flex justify-end gap-3 pt-3 border-t border-slate-100">
            <Button type="button" variant="outline" onClick={handleCancel}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={saving}>
              {editingDoc ? 'Save Changes' : 'Create Document'}
            </Button>
          </div>
        </form>
      </Modal>
    </Card>
  );
}
