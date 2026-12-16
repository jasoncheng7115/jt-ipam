<script setup lang="ts">
/**
 * 拓樸圖的「版面」選單（客戶 2026-12-16：拉好的版面可以存並設預設；使用者：每個人跟全站兩種都要）。
 *
 * 依檢視方式（子網路 / 存取層 / 交換器中心 / 自動）各自一份清單：自己的版面＋全站版面。
 * 開頁面或切換檢視方式時，套用「我的預設」，沒有才用「全站預設」，都沒有就是自動排版。
 * 座標怎麼拿、怎麼放由拓樸頁負責（capture / apply）；這裡只管清單、儲存與預設。
 */
import { computed, h, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NCheckbox, NDropdown, NForm, NFormItem, NIcon, NInput, NModal, NSpace, NTag, useDialog, useMessage } from "naive-ui";
import { CancelIcon, CheckIcon, DeleteIcon, EditIcon, GridIcon, PinIcon, PlusIcon, RefreshIcon, SaveIcon } from "@/icons";
import { apiErrMsg } from "@/api/client";
import {
  createTopologyLayout, deleteTopologyLayout, getTopologyLayout, listTopologyLayouts, setTopologyLayoutDefault,
  updateTopologyLayout, type Positions, type TopologyLayoutItem, type TopologyLayoutList, type TopologyView,
} from "@/api/topology";
import { useAuthStore } from "@/stores/auth";

const props = defineProps<{ view: TopologyView; capture: () => Positions }>();
const emit = defineEmits<{ (e: "apply", positions: Positions | null): void }>();

const { t } = useI18n();
const msg = useMessage();
const dialog = useDialog();
const auth = useAuthStore();
const isAdmin = computed(() => !!auth.me?.is_admin);

const list = ref<TopologyLayoutList | null>(null);
/** 目前套用中的版面；null＝自動排版 */
const currentId = ref<string | null>(null);
const busy = ref(false);
const current = computed(() => list.value?.items.find((i) => i.id === currentId.value) ?? null);

async function reload(): Promise<void> {
  try { list.value = await listTopologyLayouts(props.view); } catch (e) { msg.error(apiErrMsg(e)); }
}

async function use(id: string | null): Promise<void> {
  if (id === null) {
    currentId.value = null;
    emit("apply", null);
    return;
  }
  try {
    const lay = await getTopologyLayout(id);
    currentId.value = id;
    emit("apply", lay.positions ?? {});
  } catch (e) { msg.error(apiErrMsg(e)); }
}

// 開頁面、切換檢視方式：套用實際的預設（自己的優先）
watch(() => props.view, async () => {
  currentId.value = null;
  await reload();
  await use(list.value?.effective ?? null);
}, { immediate: true });

function tagsOf(i: TopologyLayoutItem): string[] {
  const out: string[] = [];
  if (i.shared) out.push(t("topology.layout_tag_site"));
  if (list.value?.my_default === i.id) out.push(t("topology.layout_tag_my_default"));
  if (list.value?.site_default === i.id) out.push(t("topology.layout_tag_site_default"));
  return out;
}

const icon = (c: unknown) => () => h(NIcon, null, { default: () => h(c as never) });

const options = computed(() => {
  const items = list.value?.items ?? [];
  const cur = current.value;
  const opts: Record<string, unknown>[] = [
    { key: "auto", label: t("topology.layout_auto"), icon: currentId.value === null ? icon(CheckIcon) : icon(RefreshIcon) },
  ];
  for (const i of items) {
    opts.push({
      key: `L:${i.id}`,
      icon: currentId.value === i.id ? icon(CheckIcon) : icon(GridIcon),
      label: () => h("span", { class: "tlm-item" }, [
        h("span", i.name),
        ...tagsOf(i).map((x) => h(NTag, { size: "small", bordered: false, style: "margin-left:6px" }, { default: () => x })),
      ]),
    });
  }
  opts.push({ type: "divider", key: "d1" });
  // 「目前套用中」用勾勾，所以儲存不用勾勾（專案的儲存圖示就是勾勾）：新增用＋、覆寫用編輯
  opts.push({ key: "save", label: t("topology.layout_save_new"), icon: icon(PlusIcon) });
  if (cur?.can_edit) opts.push({ key: "overwrite", label: t("topology.layout_overwrite", { name: cur.name }), icon: icon(EditIcon) });
  if (cur) {
    opts.push(list.value?.my_default === cur.id
      ? { key: "my_clear", label: t("topology.layout_my_default_clear"), icon: icon(PinIcon) }
      : { key: "my_set", label: t("topology.layout_my_default_set"), icon: icon(PinIcon) });
    if (isAdmin.value && cur.shared) {
      opts.push(list.value?.site_default === cur.id
        ? { key: "site_clear", label: t("topology.layout_site_default_clear"), icon: icon(PinIcon) }
        : { key: "site_set", label: t("topology.layout_site_default_set"), icon: icon(PinIcon) });
    }
  } else if (list.value?.my_default) {
    // 正在看自動排版、但有自己的預設：可以改回「開頁面時自動排版」
    opts.push({ key: "my_clear", label: t("topology.layout_my_default_clear"), icon: icon(PinIcon) });
  }
  if (cur?.can_edit) opts.push({ key: "delete", label: t("topology.layout_delete", { name: cur.name }), icon: icon(DeleteIcon) });
  return opts;
});

async function setDefault(id: string | null, scope: "me" | "site"): Promise<void> {
  try {
    const r = await setTopologyLayoutDefault(props.view, id, scope);
    if (list.value) Object.assign(list.value, r);
    msg.success(t(id ? "topology.layout_default_saved" : "topology.layout_default_cleared"));
  } catch (e) { msg.error(apiErrMsg(e)); }
}

async function onSelect(key: string): Promise<void> {
  const cur = current.value;
  if (key === "auto") return use(null);
  if (key.startsWith("L:")) return use(key.slice(2));
  if (key === "save") return openSave();
  if (key === "overwrite" && cur) {
    busy.value = true;
    try {
      await updateTopologyLayout(cur.id, { positions: props.capture() });
      await reload();
      msg.success(t("topology.layout_saved", { name: cur.name }));
    } catch (e) { msg.error(apiErrMsg(e)); } finally { busy.value = false; }
    return;
  }
  if (key === "my_set" && cur) return setDefault(cur.id, "me");
  if (key === "my_clear") return setDefault(null, "me");
  if (key === "site_set" && cur) return setDefault(cur.id, "site");
  if (key === "site_clear") return setDefault(null, "site");
  if (key === "delete" && cur) {
    dialog.warning({
      title: t("topology.layout_delete", { name: cur.name }),
      content: t(cur.shared ? "topology.layout_delete_site_confirm" : "topology.layout_delete_confirm"),
      positiveText: t("common.delete"),
      negativeText: t("common.cancel"),
      onPositiveClick: async () => {
        try {
          await deleteTopologyLayout(cur.id);
          currentId.value = null;
          await reload();
          msg.success(t("common.deleted"));
        } catch (e) { msg.error(apiErrMsg(e)); }
      },
    });
  }
}

// ── 儲存新版面 ──
const showSave = ref(false);
const saveName = ref("");
const saveShared = ref(false);
const saveAsMyDefault = ref(true);
const saveAsSiteDefault = ref(false);

function openSave(): void {
  saveName.value = "";
  saveShared.value = false;
  saveAsMyDefault.value = true;
  saveAsSiteDefault.value = false;
  showSave.value = true;
}

async function doSave(): Promise<void> {
  const name = saveName.value.trim();
  if (!name) { msg.warning(t("topology.layout_name_required")); return; }
  busy.value = true;
  try {
    const lay = await createTopologyLayout({ name, view: props.view, positions: props.capture(),
                                             shared: isAdmin.value && saveShared.value });
    if (saveAsMyDefault.value) await setTopologyLayoutDefault(props.view, lay.id, "me");
    if (isAdmin.value && saveShared.value && saveAsSiteDefault.value) {
      await setTopologyLayoutDefault(props.view, lay.id, "site");
    }
    currentId.value = lay.id;
    await reload();
    showSave.value = false;
    msg.success(t("topology.layout_saved", { name }));
  } catch (e) { msg.error(apiErrMsg(e)); } finally { busy.value = false; }
}

const buttonLabel = computed(() => current.value?.name ?? t("topology.layout_auto"));
</script>

<template>
  <n-dropdown trigger="click" :options="options as never" :disabled="busy" @select="onSelect">
    <n-button :loading="busy" data-testid="topology-layout-menu">
      <template #icon><n-icon><GridIcon /></n-icon></template>
      <span class="tlm-label">{{ t("topology.layout_button", { name: buttonLabel }) }}</span>
    </n-button>
  </n-dropdown>

  <n-modal v-model:show="showSave" preset="card" :title="t('topology.layout_save_new')" style="max-width: 440px">
    <n-form @submit.prevent="doSave">
      <n-form-item :label="t('topology.layout_name')">
        <n-input v-model:value="saveName" :maxlength="100" :placeholder="t('topology.layout_name_ph')"
                 data-testid="topology-layout-name" @keydown.enter.prevent="doSave" />
      </n-form-item>
    </n-form>
    <div class="hint">{{ t("topology.layout_save_hint") }}</div>
    <n-space vertical :size="6" style="margin-top: 10px">
      <n-checkbox v-model:checked="saveAsMyDefault" data-testid="topology-layout-my-default">
        {{ t("topology.layout_my_default_set") }}
      </n-checkbox>
      <template v-if="isAdmin">
        <n-checkbox v-model:checked="saveShared" data-testid="topology-layout-shared">
          {{ t("topology.layout_shared") }}
        </n-checkbox>
        <n-checkbox v-if="saveShared" v-model:checked="saveAsSiteDefault" data-testid="topology-layout-site-default">
          {{ t("topology.layout_site_default_set") }}
        </n-checkbox>
      </template>
    </n-space>
    <template #footer>
      <n-space justify="end">
        <n-button @click="showSave = false">
          <template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}
        </n-button>
        <n-button type="primary" :loading="busy" :disabled="busy" data-testid="topology-layout-save" @click="doSave">
          <template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}
        </n-button>
      </n-space>
    </template>
  </n-modal>
</template>

<style scoped>
.tlm-label { max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hint { font-size: 12px; opacity: .7; line-height: 1.6; }
</style>
