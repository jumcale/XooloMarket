import { useRef, useState } from "react";
import { toast } from "sonner";

import { ApiError, uploadPhoto } from "@/api/client";
import { errorText } from "@/i18n/errors";
import { useLanguage } from "@/i18n/useLanguage";

export const MAX_PHOTOS = 8;
const MAX_BYTES = 8 * 1024 * 1024;

export interface Photo {
  id: string;
  url: string;
  /** Set once the server has stored it. */
  key: string | null;
  percent: number;
}

/** The listing's photos in order (the first is the cover), including ones still uploading. */
export function usePhotos(initial: Photo[]) {
  const { t } = useLanguage();
  const [photos, setPhotos] = useState(initial);
  const queue = useRef<Promise<void>>(Promise.resolve());

  const patch = (id: string, changes: Partial<Photo>) => {
    setPhotos((list) => list.map((p) => (p.id === id ? { ...p, ...changes } : p)));
  };
  const remove = (id: string) => {
    setPhotos((list) => list.filter((p) => p.id !== id));
  };

  const upload = async (id: string, file: File, preview: string) => {
    try {
      if (file.size > MAX_BYTES) throw new ApiError(413, "file_too_large");
      const saved = await uploadPhoto(file, (percent) => {
        patch(id, { percent });
      });
      patch(id, { key: saved.storage_key, url: saved.thumb_url, percent: 100 });
    } catch (error) {
      remove(id);
      toast.error(`${file.name}: ${errorText(t, error)}`);
    } finally {
      URL.revokeObjectURL(preview);
    }
  };

  const add = (files: File[]) => {
    const room = MAX_PHOTOS - photos.length;
    if (files.length > room) toast.error(t("error.too_many_photos"));
    for (const file of files.slice(0, room)) {
      const id = crypto.randomUUID();
      const preview = URL.createObjectURL(file);
      setPhotos((list) => [...list, { id, url: preview, key: null, percent: 0 }]);
      // One at a time: parallel uploads stall each other on a slow phone connection.
      queue.current = queue.current.then(() => upload(id, file, preview));
    }
  };

  const makeCover = (id: string) => {
    setPhotos((list) => [...list.filter((p) => p.id === id), ...list.filter((p) => p.id !== id)]);
  };

  return {
    photos,
    keys: photos.flatMap((p) => (p.key ? [p.key] : [])),
    uploading: photos.some((p) => p.key === null),
    add,
    remove,
    makeCover,
  };
}
export type Photos = ReturnType<typeof usePhotos>;
