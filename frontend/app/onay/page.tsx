import ReviewHeader from "./review-header";
import SetList from "./set-list";
import styles from "./onay.module.css";

export default function ReviewListPage() {
  return (
    <>
      <div className={styles.topBar}>
        <ReviewHeader current="list" />
      </div>
      <main className={styles.listMain}>
        <h1 className={styles.listTitle}>Soru setleri</h1>
        <SetList />
      </main>
    </>
  );
}
