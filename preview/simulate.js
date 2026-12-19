// In-memory, fictional demonstration. Never included in the live page.
let asTeacher = false,
  teacherName = examples[0][2],
  allCourses = [],
  allBooks = [],
  allThreads = [],
  messagesByID = {};
const studentName = "Amina Yusuf",
  now = () => new Date().toISOString();
for (let [code, title, teacher, reading, sections] of examples) {
  let c = allCourses.find((x) => x.code === code);
  if (!c) {
    const id = allCourses.length + 1;
    c = {
      id,
      code,
      title,
      teacher,
      invite: "COURSE" + String(id).padStart(6, "0"),
      enrolled: true,
    };
    allCourses.push(c);
  }
  const id = allBooks.length + 1;
  allBooks.push({
    id,
    title: reading,
    course: c.id,
    count: sections.length,
    section: id === 1 ? 2 : 0,
    bookmark: id === 1 ? 2 : null,
    finished: false,
    touched: id === 1 ? now() : null,
    sections: sections.map(([heading, text]) => ({ heading, text })),
  });
}
allThreads.push({
  id: 1,
  book: 1,
  section: 2,
  topic: allBooks[0].sections[2].heading,
  last: exampleReply,
  updated: now(),
  newFor: "student",
});
messagesByID[1] = [
  { id: 1, from: "student", text: exampleQuestion, sent: now() },
  { id: 2, from: "lecturer", text: exampleReply, sent: now() },
];
const findBook = (id) => allBooks.find((b) => b.id === +id),
  findCourse = (id) => allCourses.find((c) => c.id === +id);
async function simulate(path, input = {}) {
  const [action, id] = path.split("/"),
    role = asTeacher ? "lecturer" : "student";
  const visibleCourses = allCourses.filter((c) =>
    asTeacher ? c.teacher === teacherName : c.enrolled,
  );
  const visibleBooks = allBooks.filter(
    (b) =>
      (asTeacher || !b.withdrawn) &&
      visibleCourses.some((c) => c.id === b.course),
  );
  if (action === "state")
    return JSON.parse(
      JSON.stringify({
        me: {
          role,
          name: asTeacher ? teacherName : studentName,
          school: "Example University, Nigeria",
        },
        books: visibleBooks.map((b) => ({
          ...b,
          section: asTeacher ? 0 : b.section,
          opened: b.touched ? 1 : 0,
          done: b.finished ? 1 : 0,
        })),
        courses: visibleCourses.map((c) => ({
          ...c,
          students: c.enrolled ? 1 : 0,
        })),
        threads: allThreads
          .filter(
            (t) =>
              !findBook(t.book).withdrawn &&
              visibleBooks.some((b) => b.id === t.book) &&
              findCourse(findBook(t.book).course).enrolled,
          )
          .map((t) => ({
            ...t,
            unread: t.newFor === role,
            waiting: messagesByID[t.id].at(-1).from !== role,
            person: asTeacher
              ? studentName
              : findCourse(findBook(t.book).course).teacher,
          })),
      }),
    );
  if (action === "switch") {
    asTeacher = !asTeacher;
    return {};
  }
  if (action === "visibility") {
    findBook(input.book).withdrawn = input.withdrawn;
    return {};
  }
  if (action === "book") return { sections: findBook(id).sections };
  if (action === "thread")
    return {
      messages: messagesByID[id].map((m) => ({ ...m, mine: m.from === role })),
    };
  if (action === "seen") {
    allThreads.find((t) => t.id === input.thread).newFor = null;
    return {};
  }
  if (action === "progress") {
    Object.assign(findBook(input.book), input, { touched: now() });
    return {};
  }
  if (action === "ask" || action === "reply") {
    if (!input.message.trim()) throw Error("Write your message first.");
    let t = allThreads.find((t) => t.id === input.thread);
    if (!t) {
      t = {
        id: allThreads.length + 1,
        book: input.book,
        section: input.section,
        topic: findBook(input.book).sections[input.section].heading,
      };
      messagesByID[t.id] = [];
    }
    teacherName = findCourse(findBook(t.book).course).teacher;
    t.last = input.message;
    t.updated = now();
    t.newFor = asTeacher ? "student" : "lecturer";
    allThreads = [t, ...allThreads.filter((x) => x !== t)];
    const ms = messagesByID[t.id];
    ms.push({ id: ms.length + 1, from: role, text: t.last, sent: t.updated });
    return { thread: t.id };
  }
  if (action === "create") {
    const id = allCourses.length + 1;
    allCourses.push({
      ...input,
      id,
      teacher: teacherName,
      invite: "COURSE" + String(id).padStart(6, "0"),
      enrolled: false,
    });
    return { course: id };
  }
  if (action === "join") {
    const c = allCourses.find((c) => c.invite === input.code.toUpperCase());
    if (!c)
      throw Error("Use a code created in the lecturer view of this demo.");
    c.enrolled = true;
    return { course: c.id };
  }
  if (action === "roster")
    return {
      people: findCourse(id).enrolled
        ? [{ id: 1, name: studentName, user: "amina" }]
        : [],
    };
  if (action === "remove" || action === "rotate") {
    const c = findCourse(input.course);
    if (action === "remove") c.enrolled = false;
    c.invite = "DEMO" + String(Date.now()).slice(-8);
    return {};
  }
  if (action === "import") {
    const f = input.get("file");
    if (!/\.txt$/i.test(f.name)) throw Error("Use a .txt file in this demo.");
    return { text: await f.text() };
  }
  if (action === "invite")
    return {
      link: "https://www.learn.newsoftplc.net/invite/example-only/",
      emailed: false,
    };
  if (action === "uninvite") return {};
  if (action === "export")
    return {
      profile: { name: asTeacher ? teacherName : studentName, role },
      note: "The standalone demo keeps no records after you reload.",
    };
  if (action === "publish" || action === "revise") {
    const sections = input.body
      .trim()
      .split(/(?=^# +\S)/m)
      .filter((s) => s.trim())
      .map((s) => {
        const lines = s.trim().split("\n"),
          heading = s.startsWith("# ")
            ? lines.shift().slice(2)
            : "Introduction";
        if (!lines.join("").trim())
          throw Error("Add text after each section heading.");
        return { heading, text: lines.join("\n").trim() };
      });
    if (!sections.length) throw Error("Add reading text.");
    if (action === "revise") {
      const b = findBook(input.book);
      Object.assign(b, { title: input.title, sections, count: sections.length });
      b.section = Math.min(b.section, b.count - 1);
      if (b.bookmark !== null && b.bookmark >= b.count) b.bookmark = null;
      return {};
    }
    const id = allBooks.length + 1;
    allBooks.unshift({
      id,
      title: input.title,
      sections,
      count: sections.length,
      course: input.course,
      section: 0,
      bookmark: null,
      touched: null,
      finished: false,
    });
    return { book: id };
  }
  throw Error("This action needs the server version.");
}
