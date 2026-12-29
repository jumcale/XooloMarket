import { ImagePlus, Star, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { MAX_PHOTOS, type Photos } from "@/features/sell/usePhotos";
import { useLanguage } from "@/i18n/useLanguage";

export function PhotoStep({ photos: state }: { photos: Photos }) {
  const { t } = useLanguage();
  const { photos, add, remove, makeCover } = state;
  return (
    <div className="space-y-4">
      <p id="photos-hint" className="text-sm text-muted-foreground">
        {t("sell.photosHint")}
      </p>
      {photos.length < MAX_PHOTOS && (
        <label className="flex min-h-28 cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-input p-4 font-medium text-primary hover:bg-accent has-focus-visible:outline-2 has-focus-visible:outline-ring">
          <ImagePlus aria-hidden className="size-7" />
          {t("sell.addPhotos")}
          <input
            type="file"
            multiple
            accept="image/jpeg,image/png,image/webp"
            aria-describedby="photos-hint"
            className="sr-only"
            onChange={(event) => {
              add([...(event.target.files ?? [])]);
              event.target.value = ""; // so the same file can be picked again
            }}
          />
        </label>
      )}
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {photos.map((photo, i) => (
          <li key={photo.id} className="overflow-hidden rounded-xl border bg-card">
            <div className="relative">
              <img src={photo.url} alt="" className="aspect-4/3 w-full bg-muted object-cover" />
              {i === 0 && (
                <span className="absolute top-2 left-2 rounded-full bg-primary px-2.5 py-1 text-xs font-medium text-primary-foreground">
                  {t("sell.cover")}
                </span>
              )}
            </div>
            {photo.key === null ? (
              <div className="p-3 text-sm">
                <progress
                  max={100}
                  value={photo.percent}
                  aria-label={t("sell.uploading", { percent: photo.percent })}
                  className="h-2 w-full accent-primary"
                />
                <span aria-hidden>{t("sell.uploading", { percent: photo.percent })}</span>
              </div>
            ) : (
              <div className="flex justify-end gap-1 p-1">
                {i > 0 && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={t("sell.makeCover", { n: i + 1 })}
                    onClick={() => {
                      makeCover(photo.id);
                    }}
                  >
                    <Star aria-hidden />
                  </Button>
                )}
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={t("sell.removePhoto", { n: i + 1 })}
                  onClick={() => {
                    remove(photo.id);
                  }}
                >
                  <Trash2 aria-hidden />
                </Button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
