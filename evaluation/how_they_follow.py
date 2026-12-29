"""Written examples of what somebody says straight after he has answered them, for evaluation/train.py. None of them is in a locked set."""

FOLLOWS = {
    "again": """try again
have another go
again
one more time
do it again
give it another go
retry
go again
once more
redo it
another attempt please
try that again
try again please dave
nope, try again
no, have another go
can you do that again
let's try that one more time
run it again
have a second go at it
take two
start again
do that one over
try harder
come on, try again
go on, one more go
and again
do it properly this time
one more try mate
have another crack at it
again but better
have another bash at it
another stab at it please
give it another whirl
another shot at that
have another crack
you need to redo that
want to try that again
think again
look again
look at that again
check again
read it again
have a proper go at it""",
    "wrong": """that's wrong
wrong
no it isn't
no it's not
that's not right
you've got that wrong
nah that's not it
incorrect
that's not what it means
that's not what I asked
not what I meant
that's rubbish
that's bollocks mate
you're wrong
nope
no
that can't be right
that doesn't sound right
I don't think that's right
pretty sure that's wrong
you've made that up
it's actually the other one
no, it's tuesday
it isn't, it's 1912
that's not even close
way off
you've misread it
that makes no sense
you've got the wrong end of the stick
that isn't icelandic
not even slightly
er no
that's the wrong answer
swing and a miss
you've answered the wrong thing
you didn't answer my question
that's nothing to do with what I asked
what are you on about, I asked about the oven
no I said the red one
you've mixed them up
that's not how you spell it
it was the other way round
my teacher says it's 12
google says otherwise
harry says that's wrong
you've misunderstood
you misunderstood me
wrong idea mate
that's the wrong one
still wrong
still not right
not convinced
you've got that the wrong way round
you've got it backwards
it's the opposite
isn't it the other one
isn't it leeds
I thought it was blue
I thought it was 1945
nah mate
no mate
that's not true
not true
that doesn't add up""",
    "sure": """are you sure
you sure?
sure?
really?
is that right
is that right though
positive?
are you certain
certain?
double check that
can you check that
you sure about that
are you sure about that mate
you 100% on that
is that definitely right
that right?
would you bet on it
how sure are you
check your working
have you checked that
is it really
are you just guessing
did you make that up
you're not making that up are you
seriously?
that doesn't seem right, are you sure
hmm, sure about that?""",
    "change": """shorter
make it shorter
simpler please
in english
say that in plain english
explain it like I'm five
more detail
in km
in miles
what's that in pounds
and in spanish
now do it in french
bit longer
a bit brighter
less than that
too much
that's too bright now
not that much
more
even more
bigger
now make it black and white
and crop it as well
can you do it without the jargon
as a list
make it funnier
less formal
make it more polite
same again but for two people
now for 200 miles
do the same for this one
and the other one
put it in bullet points
just the number
just tell me the answer
skip the waffle
now the other way round
with metric
turn it down a bit
undo that
go back to the first one
take the text off""",
    "more": """why
why's that
how come
how do you know
how does that work
and then what
what happens after that
what about the a321
what about tomorrow
and if it's raining
what if I don't have one
how long does that take
how much is that
is that a lot
which one's better
where do I get one
is it expensive
does it hurt
can I do it myself
what do you mean
what does that mean
in what way
like what
such as
who told you that
and what about the wings
is that the same for boeing
so which should I get
should I be worried
what else
anything else
go on
tell me more
and the second one
how many
when
where
which one
is that per person
never done it before
I've only got the small one
I tried that already
it's a 2019 model
about 40 miles
twice a week
for my dad
on windows 11
the blue one
it says error 5
still not working
didn't work
yeah but it's raining
I can't reach it
that's done, what's next""",
    "done": """thanks
cheers mate
ta
ta x
nice one
legend
brilliant
perfect
that worked
sorted
lovely
spot on
you're a star
great, thanks dave
haha
lol
ok
okay cool
fair enough
got it
good lad
love it
amazing
that's better
much better
wow
makes sense
thought so
knew it
I was right then
kidding
only joking
never mind
forget it
doesn't matter
leave it
right I'm off
bye
night""",
}
FOLLOWS = {k: v.split("\n") for k, v in FOLLOWS.items()}
