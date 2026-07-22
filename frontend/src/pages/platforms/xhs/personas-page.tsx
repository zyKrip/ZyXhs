import {
  DeleteOutlined,
  EditOutlined,
  IdcardOutlined,
  PlusOutlined,
  ReloadOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Col,
  Empty,
  Form,
  Input,
  message as antMessage,
  Modal,
  Popconfirm,
  Row,
  Spin,
  Tag,
  Typography,
} from "antd";
import { useEffect, useState } from "react";

import { PageHeader } from "../../../components/layout/app-shell";
import {
  createAiPersona,
  deleteAiPersona,
  fetchAiPersonas,
  updateAiPersona,
} from "../../../lib/api";
import { formatShanghaiTime } from "../../../lib/time";
import type { AiPersona } from "../../../types";

const { Text, Paragraph } = Typography;
const { TextArea } = Input;

const panelStyle: React.CSSProperties = {
  background: "#1a1a1a",
  borderRadius: 8,
  border: "1px solid #303030",
};

type PersonaFormValues = {
  name: string;
  bio: string;
  tone: string;
  audience: string;
  extra_instruction: string;
};

const EMPTY_FORM: PersonaFormValues = { name: "", bio: "", tone: "", audience: "", extra_instruction: "" };

export function XhsPersonasPage() {
  const [personas, setPersonas] = useState<AiPersona[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingPersona, setEditingPersona] = useState<AiPersona | null>(null);
  const [form, setForm] = useState<PersonaFormValues>(EMPTY_FORM);
  const [isSaving, setIsSaving] = useState(false);

  async function loadPersonas() {
    setIsLoading(true);
    setError(null);
    try {
      const result = await fetchAiPersonas();
      setPersonas(result.items);
    } catch {
      setError("加载 AI 博主列表失败。");
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadPersonas();
  }, []);

  function openCreate() {
    setEditingPersona(null);
    setForm(EMPTY_FORM);
    setModalOpen(true);
  }

  function openEdit(persona: AiPersona) {
    setEditingPersona(persona);
    setForm({
      name: persona.name,
      bio: persona.bio,
      tone: persona.tone,
      audience: persona.audience,
      extra_instruction: persona.extra_instruction,
    });
    setModalOpen(true);
  }

  async function handleSave() {
    if (!form.name.trim()) {
      antMessage.warning("请填写博主名称");
      return;
    }
    setIsSaving(true);
    try {
      if (editingPersona) {
        const updated = await updateAiPersona(editingPersona.id, { ...form, name: form.name.trim() });
        setPersonas((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
        antMessage.success(`AI 博主「${updated.name}」已更新`);
      } else {
        const created = await createAiPersona({ ...form, name: form.name.trim() });
        setPersonas((prev) => [created, ...prev]);
        antMessage.success(`AI 博主「${created.name}」已创建`);
      }
      setModalOpen(false);
    } catch {
      antMessage.error("保存失败，请稍后重试。");
    } finally {
      setIsSaving(false);
    }
  }

  async function handleDelete(personaId: number) {
    try {
      await deleteAiPersona(personaId);
      setPersonas((prev) => prev.filter((p) => p.id !== personaId));
      antMessage.success("AI 博主已删除，绑定它的自动任务将改用默认风格。");
    } catch {
      antMessage.error("删除失败。");
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <PageHeader
        eyebrow="XHS AI Personas"
        title="AI 博主"
        description="创建虚拟博主人设（定位、语气、受众），草稿工坊和自动运营的 AI 生成与改写将按人设输出，让内容风格统一、更像真人博主。"
        action={
          <Button icon={<ReloadOutlined />} onClick={loadPersonas} loading={isLoading}>
            刷新
          </Button>
        }
      />

      {error && <Alert type="error" message={error} showIcon closable onClose={() => setError(null)} />}

      {isLoading ? (
        <Card style={panelStyle}>
          <div style={{ textAlign: "center", padding: 48 }}>
            <Spin size="large" />
          </div>
        </Card>
      ) : personas.length === 0 ? (
        <Card style={panelStyle}>
          <Empty
            image={<IdcardOutlined style={{ fontSize: 48, color: "#8c8c8c" }} />}
            imageStyle={{ height: 64 }}
            description={
              <div>
                <Text strong style={{ fontSize: 16 }}>还没有 AI 博主</Text>
                <br />
                <Text type="secondary">创建一个虚拟博主人设，AI 生成和改写会按人设的定位、语气和受众输出。</Text>
              </div>
            }
          >
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
              创建 AI 博主
            </Button>
          </Empty>
        </Card>
      ) : (
        <Row gutter={[16, 16]}>
          {personas.map((persona) => (
            <Col xs={24} md={12} xl={8} key={persona.id}>
              <Card
                style={panelStyle}
                styles={{ header: { borderBottom: "1px solid #303030" } }}
                title={
                  <span>
                    <IdcardOutlined style={{ marginRight: 8, color: "#1668dc" }} />
                    {persona.name}
                  </span>
                }
                extra={
                  <span>
                    <Button size="small" type="text" icon={<EditOutlined />} onClick={() => openEdit(persona)} />
                    <Popconfirm title="确认删除此 AI 博主？" onConfirm={() => handleDelete(persona.id)} okText="删除" cancelText="取消">
                      <Button size="small" type="text" danger icon={<DeleteOutlined />} />
                    </Popconfirm>
                  </span>
                }
              >
                {persona.bio && (
                  <Paragraph type="secondary" ellipsis={{ rows: 2 }} style={{ fontSize: 13, marginBottom: 8 }}>
                    {persona.bio}
                  </Paragraph>
                )}
                <div style={{ display: "flex", flexWrap: "wrap", gap: 4, marginBottom: 8 }}>
                  {persona.tone && <Tag color="blue">语气：{persona.tone.length > 16 ? `${persona.tone.slice(0, 16)}…` : persona.tone}</Tag>}
                  {persona.audience && <Tag color="purple">受众：{persona.audience.length > 16 ? `${persona.audience.slice(0, 16)}…` : persona.audience}</Tag>}
                </div>
                {persona.extra_instruction && (
                  <Paragraph type="secondary" ellipsis={{ rows: 2 }} style={{ fontSize: 12, marginBottom: 8 }}>
                    要求：{persona.extra_instruction}
                  </Paragraph>
                )}
                <Text type="secondary" style={{ fontSize: 11 }}>
                  创建于 {formatShanghaiTime(persona.created_at)}
                </Text>
              </Card>
            </Col>
          ))}
        </Row>
      )}

      {personas.length > 0 && (
        <Button type="primary" icon={<PlusOutlined />} onClick={openCreate} block>
          创建 AI 博主
        </Button>
      )}

      <Modal
        title={editingPersona ? `编辑 AI 博主「${editingPersona.name}」` : "创建 AI 博主"}
        open={modalOpen}
        onOk={handleSave}
        onCancel={() => setModalOpen(false)}
        confirmLoading={isSaving}
        okText="保存"
        cancelText="取消"
      >
        <Form layout="vertical" style={{ marginTop: 16 }}>
          <Form.Item label="博主名称" required>
            <Input
              placeholder="如：轻食主理人小满"
              value={form.name}
              onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
              maxLength={64}
            />
          </Form.Item>
          <Form.Item label="人设定位">
            <TextArea
              placeholder="如：95 后减脂餐博主，坚持低卡不将就口味，分享 15 分钟快手轻食和外食避雷"
              value={form.bio}
              onChange={(e) => setForm((f) => ({ ...f, bio: e.target.value }))}
              rows={3}
              maxLength={2000}
            />
          </Form.Item>
          <Form.Item label="语气风格">
            <Input
              placeholder="如：亲切自然、爱用 emoji、偶尔自嘲、避免营销腔"
              value={form.tone}
              onChange={(e) => setForm((f) => ({ ...f, tone: e.target.value }))}
              maxLength={512}
            />
          </Form.Item>
          <Form.Item label="目标受众">
            <Input
              placeholder="如：25-35 岁上班族女性，关注健康饮食和身材管理"
              value={form.audience}
              onChange={(e) => setForm((f) => ({ ...f, audience: e.target.value }))}
              maxLength={512}
            />
          </Form.Item>
          <Form.Item label="补充创作要求（可选）">
            <TextArea
              placeholder="如：正文分段清晰，结尾抛出互动问题；不出现具体品牌名"
              value={form.extra_instruction}
              onChange={(e) => setForm((f) => ({ ...f, extra_instruction: e.target.value }))}
              rows={3}
              maxLength={2000}
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
