import { vi } from 'vitest';

// shared by the class list and class page tests: Ada is in Primary 1, Bola has no class
const term = { id: 1, name: 'First Term', start_date: '2026-09-01', end_date: '2026-12-31', term_number: 1, academic_year: 2026 };
const charge = { term_id: 1, payment_type: 'school_fee', class_code: null, student_id: null, target_name: '', removable: true, expected: 0 };
const owed = (id: number, amount: number, paid = 0) => ({ id, name: `Fee ${id}`, payment_type: 'school_fee', amount, full_amount: amount, paid });
const student = (id: number, name: string) => ({ id, name, guardian_name: null, guardian_phone: null, is_active: true, created_at: '', current_payment_reference: null });

export const api = {
  getTerms: vi.fn(async () => [term]),
  listClasses: vi.fn(async () => [
    { id: 1, code: 'P1', name: 'Primary 1', is_active: true, teacher_name: null },
    { id: 2, code: 'P2', name: 'Primary 2', is_active: true, teacher_name: null },
  ]),
  listStudents: vi.fn(async () => [student(7, 'Ada Obi'), student(8, 'Bola Ade')]),
  listPaymentTypes: vi.fn(async () => []),
  listTeachers: vi.fn(async () => []),
  listCharges: vi.fn(async () => [
    { ...charge, id: 1, name: 'School fee', amount: 10, class_code: 'P1', student_count: 1, collected: 10, expected: 10 },
    { ...charge, id: 2, name: 'Book fee', amount: 20, class_code: 'P1', student_count: 1, collected: 0, expected: 20 },
    { ...charge, id: 3, name: 'Extra fee', amount: 30, student_id: 7, student_count: 1, collected: 30, expected: 30 },
  ]),
  listEnrollmentsForTerm: vi.fn(async () => [{
    enrollment_id: 1, student_id: 7, student_name: 'Ada Obi', class_code: 'P1', serial_number: 1, payment_reference: 'MLS/P1/26-101',
    charges: [owed(1, 10, 10), owed(2, 20), owed(3, 30, 30)], receipts: [], total_due: 60, amount_paid: 40, paid: 40, brought_forward: 0, credit: 0, from_family: 0, from_other_terms: 0,
    discount: null, family_id: null, family_name: null,
  }]),
  createStudent: vi.fn(async () => student(9, 'Chi Eze')),
  createEnrollment: vi.fn(async () => ({})),
  updateStudent: vi.fn(async () => ({})),
  setStudentDiscount: vi.fn(async () => ({})),
  listFamilies: vi.fn(async () => [{ id: 3, name: 'Obi Family', prefix: 'OBI', guardian_name: 'Mrs Obi', guardian_phone: null, student_ids: [7, 8] }]),
  listFamiliesForTerm: vi.fn(async () => [{
    id: 3, name: 'Obi Family', prefix: 'OBI', guardian_name: 'Mrs Obi', guardian_phone: null, student_ids: [7, 8],
    payment_reference: 'MLS/OBI/26-103', total_due: 60, paid: 40, owing: 20, credit: 0, receipts: [],
    members: [
      { student_id: 7, student_name: 'Ada Obi', class_code: 'P1', payment_reference: 'MLS/P1/26-101', discounted: false, total_due: 60, paid: 40, owing: 20 },
      { student_id: 8, student_name: 'Bola Ade', class_code: null, payment_reference: null, discounted: false, total_due: 0, paid: 0, owing: 0 },
    ],
  }]),
  createFamily: vi.fn(async () => ({ id: 4 })),
  updateFamily: vi.fn(async () => ({ id: 3 })),
  recordFamilyPayment: vi.fn(async () => ({})),
  autoMatchStudentPayments: vi.fn(async () => ({ matched: 2, held_for_review: 0 })),
};
