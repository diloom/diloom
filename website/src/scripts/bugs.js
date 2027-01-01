// Five bugs found in real projects while their rules were being written down, each then checked in its code.
// The code is rewritten and shortened, and moved to another trade: nothing here names a project.
// A plain script, and not a module of data: film/bugs.html reads it from the disk.
// bug: the line to find; mark: what is wrong in it.
globalThis.BUGS = [
  { rule: 'Only open quotes ask for an approval of their discount', file: 'QuoteForm.php', bug: 1, mark: '=',
    code: ['$floor = $quote->floorPrice();', "if ($quote->status = 'open') {", '    if ($price < $floor) {', '        $this->askApproval($quote);', '    }', '}'],
    why: 'One = where two were meant.', then: 'Every quote is taken for an open one.' },
  { rule: 'Abandoned requests are closed after 60 days', file: 'CloseOldRequests.php', bug: 2, mark: 'die();',
    code: ['public function handle(): int', '{', '    die(); // ticket 4127', '    $old = Request::quietFor(days: 60);', '    $old->each->close();', '    return self::SUCCESS;', '}'],
    why: 'The job stops at its first line.', then: 'It starts on time, and closes nothing.' },
  { rule: 'A notification with a wrong signature is refused', file: 'SignatureWebhook.php', bug: 3, mark: "['ok' => $ok]",
    code: ['$body = $request->getContent();', "$mine = hash_hmac('sha256', $body, $key);", '$ok = hash_equals($mine, $theirs);', "Log::info('signature', ['ok' => $ok]);", '$this->process($body);'],
    why: 'The answer is logged, and never used.', then: 'Any notification goes through.' },
  { rule: 'The export gives the name and birth date of each person', file: 'export.py', bug: 4, mark: '"PERSON"',
    code: ['KINDS = ["NATURAL_PERSON", "COMPANY"]', '', 'def row(contact):', '    line = {"id": contact.id}', '    if contact.kind == "PERSON":', '        line["name"] = contact.name', '        line["born"] = contact.birth_date', '    return line'],
    why: 'The value stored is NATURAL_PERSON.', then: 'No name, no birth date is ever exported.' },
  { rule: 'Deleting a manager leaves the customers as they are', file: 'models.py', bug: 5, mark: 'Customer',
    code: ['class Customer(Model):', '    def delete(self):', '        Contract.where(customer=self.id).delete()', '        super().delete()', '', 'class Manager(Customer):', '    """Looks after customers."""'],
    why: 'A manager inherits the delete of a customer.', then: 'Delete manager 12: customer 12 loses their contracts.' },
];
