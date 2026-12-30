import { useDialog } from "naive-ui";
import { useI18n } from "vue-i18n";
import { cachedDeviceModel, changeModelImage } from "@/api/deviceModels";

/** 換掉型號的圖。零食包換成紅色或黃色的，先問一聲（機房的老規矩是放綠色的）。取消回 false */
export function useModelPhoto() {
  const dialog = useDialog();
  const { t } = useI18n();
  async function change(id: string, side: "front" | "rear", file: File | null): Promise<boolean> {
    const m = file && await cachedDeviceModel(id);
    if (file && m && (await import("@/faceplate")).bagOf(m)) {
      const colour = await (await import("@/faceplate/bag")).alarmColourOf(file);
      if (colour && !await sure(colour)) return false;
    }
    await changeModelImage(id, side, file);
    return true;
  }
  const sure = (colour: "red" | "yellow") => new Promise<boolean>((resolve) => {
    dialog.warning({ title: t("device_models.bag_title"), content: t(`device_models.bag_${colour}`), positiveText: t("device_models.bag_yes"), negativeText: t("device_models.bag_no"),
      onPositiveClick: () => resolve(true), onNegativeClick: () => resolve(false), onClose: () => resolve(false), onMaskClick: () => resolve(false), onEsc: () => resolve(false) });
  });
  return { change };
}
