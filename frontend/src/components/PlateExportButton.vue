<script setup lang="ts">
/** 把畫面上的設備圖（含目前的硬碟配置、蓋板與已裝的配件）匯出成一張 SVG、PNG 或 draw.io。`from` 是放圖的容器，每一面的外框標 `data-face`。 */
import { useI18n } from "vue-i18n";
import { NButton, NDropdown, NIcon } from "naive-ui";
import { useExportBusy } from "@/composables/useExportBusy";
import { usePlateStyle } from "@/composables/usePlateStyle";
import { ExportIcon } from "@/icons";
import { exportSheet, pictureOf, type Face } from "@/utils/platePictures";

const props = defineProps<{ from: HTMLElement | null; model: string; /** 裝置名稱；只看型號時不給 */ name?: string; disabled?: boolean; size?: "small" | "medium" }>();
const { t } = useI18n();
const { exporting, run } = useExportBusy(), { plateStyle } = usePlateStyle();
const formats = [{ label: "SVG", key: "svg" }, { label: "PNG", key: "png" }, { label: "draw.io", key: "drawio" }];
function onExport(fmt: "svg" | "png" | "drawio") {
  void run(async () => {
    const faces = [...(props.from?.querySelectorAll<HTMLElement>("[data-face]") ?? [])].flatMap((f): Face[] => {
      const el = f.querySelector<SVGSVGElement | HTMLImageElement>("svg.faceplate, img"), pic = el && pictureOf(el, el.getBoundingClientRect(), 1, plateStyle.value === "line");
      return pic ? [{ label: f.dataset.face ?? "", pic }] : [];
    });
    const name = props.name || props.model;
    if (faces.length) await exportSheet(fmt, { title: props.name ? `${props.name} (${props.model})` : props.model, name, model: props.model, faces }, name.replace(/[\\/:*?"<>|\s]+/g, "_"));
  });
}
</script>

<template>
  <n-dropdown trigger="click" :options="formats" :disabled="disabled || exporting" @select="onExport">
    <n-button :size="size ?? 'medium'" data-testid="plate-export" :loading="exporting" :disabled="disabled || exporting"><template #icon><n-icon><ExportIcon /></n-icon></template>{{ t("common.export") }}</n-button>
  </n-dropdown>
</template>
