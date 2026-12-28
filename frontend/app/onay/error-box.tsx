import styles from "./onay.module.css";

export default function ErrorBox({ title, detail, onRetry }: { title: string; detail: string | null; onRetry?: () => void }) {
  return (
    <div role="alert" className={styles.error}>
      <strong>{title}</strong>
      {detail && <p>{detail}</p>}
      {onRetry && (
        <button type="button" className={styles.smallButton} onClick={onRetry}>
          Yeniden dene
        </button>
      )}
    </div>
  );
}
