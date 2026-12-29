"""Written examples of what people want done, for evaluation/train.py. Nobody real said any of these, and none of them is in a locked set.

WANTS is what sort of job it is. STEPS is what they want done to a picture, and a line can be under more than one."""

STEPS = {
    "enhance": """enhance this
can you enhance this pic
enhance
make this look better
make it look nicer would you
improve the quality of this photo
can you work your magic on this
sort this photo out for me
tidy this picture up a bit
this looks rubbish, can you improve it
make this picture look decent
give this a bit of a glow up
can you make my photo look more professional
clean this up and make it look good
fix this picture please
touch this up for me would ya
jazz this photo up
make it pop
can u inhance this for me
enhnace this pls
polish this up a bit
do something with this photo, it looks crap
work on this pic for me, needs help
could you improve this screenshot
up the quality on this
make this hd
make it better quality
this needs some love, can you give it a once over
better quality version of this please
do your thing with this one
can you save this photo
my phone camera's awful, can you rescue this
see what you can do with this
any chance you can improve on this
have a go at this one for me
can you make this one look good
make it look less naff
this wants tidying up
make it look like a proper photographer took it
can you sort the quality out
make this nice for me
enhance it
enhance my photo
do an enhance on this
give it the works
it's a terrible photo, help
make this presentable
bring out the best in this
run it through your thing and make it better""",
    "size": """upscale this to 4k
make this 1080p
can you make it bigger
blow this up for me
I need this in 2k for my monitor
increase the resolution
higher res version please
can you make this wallpaper size
turn this into 4k
upscale it
this is tiny, make it larger
double the size of this
make it twice as big
resize this to 1920x1080
enlarge this photo
I want to print this but it's too small
make this big enough for a poster
get this up to 1440p
can you scale this up
make it 3 times bigger
resize it to 800x600
shrink this down to 500 wide
make the picture smaller
can you make this a smaller size, 640x480
bring the resolution up a bit
low res this, any chance of a bigger one
it's only 400 pixels wide, need it proper size
make it fit a 4k telly
I want this as my desktop background and it's too small
full hd please
make it 1200 pixels wide
the res on this is shocking, bump it up
any chance of that in 4k
get that up to full hd
bump it up to 1440p
get this bigger for my wall
need a massive version of this
I want it to fill my screen
make it large
can I have this in a higher resolution
too small this, need it bigger
get me a 2k version
four times the size please
make it 50% smaller
get it down to 300 across
half the size please""",
    "sharper": """sharpen this
make it sharper
this came out blurry, can you fix it
can you unblur this
it's a bit out of focus, sort it
deblur this picture
can you make the writing on this clearer
too soft this, crisp it up
the text is all fuzzy, make it readable
my hands were shaking when I took this, any chance
sharpen the edges up
make the plane less blurry
can't make out the number plate, can you sharpen it
bring it into focus
clearer please
it's gone all fuzzy when I zoomed, fix it
make the detail stand out more
I moved when I took it, can you steady it up
bit blurred innit, can you do owt
can you get rid of the blur
get this in focus for me
sort the blur out
bring the focus back
can you focus it
can't read it, sharpen it up
give it a little sharpen
crisper please
it wants to be sharper
make it less fuzzy
I need to be able to read this, make it clear
this one's come out soft""",
    "cleaner": """get rid of the grain
denoise this
it's really noisy, clean it up
take the noise out of this
this is dead grainy, can you smooth it
remove the speckles
too much noise in the dark bits
clean up the graininess
it's all speckly from the low light
smooth the grain out
night shot, came out all grainy, can you fix that
there's loads of iso noise in this
get rid of all the jpeg blotches
it's gone all blocky, can you clean it
those little dots all over it, can you lose them
reduce the noise please
whatsapp has butchered this, all blocky
the compression's made a mess of it, clean it up
less noise
less grain
it's got loads of noise, sort it
get shot of the grain
clean the noise up
make it smoother, it's all grainy""",
    "brighter": """make this brighter
brighten this up
it's too dark
can't see anything in this, lighten it
lighten the shadows
this is well dark, can you sort it
bring the brightness up
can you make it lighter
you can't see my face, it's too dark
turn the light up on this
underexposed this one, fix it
up the exposure
needs more light
took this at night and you can't see owt
the flight deck's pitch black in this, brighten it
brighter please
lift the dark bits
a bit gloomy this, lighten it up
can you make it look less dark
a lot lighter
bit brighter
could be brighter
it wants to be lighter
too dark this, do something
make it so you can see what's in it
more light on it
came out dark, can you help
it was dead dark in there, do what you can
lift it a bit, it's gloomy
it's come out dim
too dim this
it was so dim in there, sort it
bit dim innit""",
    "darker": """make it darker
too bright, tone it down
darken this
it's overexposed
bring the brightness down
the sky's blown out, can you darken it
less bright please
it's blinding that, turn it down
dim it a bit
the flash has washed it out, make it darker
turn the exposure down
can you make this a bit moodier and darker
a bit darker
too light this
it's come out too bright
it's all white, bring it down
sun's bleached it, darken it
way too bright, sort it""",
    "contrast": """more contrast
up the contrast
it looks flat, give it some punch
it's all washed out, can you fix it
make the blacks blacker
it's a bit hazy, cut through it
add some contrast to this
looks faded and flat, punch it up
the fog's made it all grey, more contrast
bit milky looking, deepen it
make it punchier
a touch more contrast
give it more punch
looks dull and flat, help it out
more depth to it
it's gone all grey and misty, fix it""",
    "softer": """less contrast
the contrast is too harsh, soften it
tone the contrast down
it's too contrasty
make it a softer look, less harsh
flatten it out a bit, it's too stark""",
    "balance": """fix the colours
the colours look off
everything's gone orange, can you correct it
it's got a blue tint, get rid of it
fix the white balance
my skin looks yellow in this, sort it
correct the colour on this
the white's not white, can you fix that
why's it all green, take that out
colour correct this
get rid of the yellow
the indoor lights have made it all orange, fix it
make the colours look natural
neutralise the colours
we all look orange, fix the colours
everyone's gone yellow, correct it
the colour's all wrong, put it right
make the white bits actually white
get rid of the orange
sort the colours, it was under a street light""",
    "warmer": """make it warmer
warm the colours up
more of a sunset feel
warmer tones please
it looks cold, warm it up
give it a golden look
bit more orange and cosy
a bit warmer
slightly warmer please
make it feel cosy""",
    "cooler": """make it cooler, more blue
cool the colours down
colder tones
make it look icy
bluer please
give it a cold wintery look
a bit cooler
slightly bluer
less orange, more blue""",
    "colour": """more colour
make the colours pop
boost the saturation
more vibrant please
the colours are dull, bring them out
make it more colourful
the sky wants to be bluer and the grass greener
liven the colours up
saturate it more
it's a bit drab, more colour in it
brighter colours
stronger colours
more colourful please
a bit more colour""",
    "muted": """less saturated
tone the colours down
the colours are too much, calm them down
desaturate it a bit
make it a bit more muted
it's too garish, mute it
less colour, more subtle
softer colours
a bit less colour
colours down a bit""",
    "grey": """make it black and white
turn this black and white
can you do this in b&w
greyscale please
take the colour out of it completely
I want it in black n white
make it monochrome
convert to grayscale
black and white version of this please
black and white
b&w please
no colour, just black and white
lose the colour
drop the colour out of it
take all the colour out""",
    "sepia": """make it sepia
make it look like an old photo
give it a vintage brown look
old timey look please
sepia tone this
make it look like it's from the 1920s""",
    "blur": """blur this
make it blurry
blur it out so you can't read it
put a blur on the whole thing
make this out of focus on purpose
I need this blurred for a background
blur the lot
make it so nobody can read it, blur it
fuzz it up so you can't see""",
    "restore": """restore this old photo
this is my nan in the 50s, can you fix it up
old family photo, can you restore it
it's an old print that's faded, bring it back to life
can you repair this old picture
this photo's from 1974 and it's in a right state, can you help it
restore it please
bring this old one back to life
scanned this from the loft, can you make it look new
the old wedding photo has faded, can you restore the colour
this is my grandad in the war, can you clean it up
found this from 1965, can you do anything with it
great gran's wedding, any chance you can bring it back
this is really old and faded, help it
any hope for this old photo
really old one this, can you make it good again""",
    "crop": """crop this square
crop it
crop it to 16:9
cut the edges off
trim it down to just the middle
crop out the top half
just the left side please
zoom in on the middle
make it square for my profile picture
can you cut this down so it's just the bottom half
crop it to 4:3
take the right hand side off
chop the bottom off it
I need this square
trim the sides
square please
make a square version for discord
just the middle bit
only want the top half
cut it down to the plane in the middle
make it widescreen
crop it for instagram""",
    "turn": """rotate this
turn it the right way up
it's sideways, fix it
rotate 90 degrees
it's upside down
turn it clockwise
can you spin this round, it's come out on its side
rotate it left
flip it the right way up
turn this 180
why's it sideways, sort it out
straighten this up it's on its side
it's on its side, turn it
spin it round
rotate it
the other way up
it's come out sideways
quarter turn please
turn it to the left""",
    "flip": """flip it
mirror this
flip it horizontally
mirror image please
the writing's backwards, flip it
reverse this left to right
flip it vertically
can you make him face the other way, just mirror it
selfie's come out back to front, flip it
like a mirror
swap left and right
mirror it for me
it's back to front""",
    "words": """put "happy birthday" on it
add a caption saying when the kettle's broken
write LEGEND across the bottom
add the text "monday" at the top
make a meme of this that says me on a monday
put my name on it, Sam
caption this "send help"
add some words: gone fishing
stick "best landing ever" on the bottom
whack the words top gun on it
can you put text on this saying sold
whack "not today" on it
put "RIP the kettle" across the top
write "best day ever" on it
can you add "sorry" at the bottom""",
    "format": """convert this to png
save it as a jpg
can I have that as a jpeg
turn it into a webp
make it a png
change the format to jpg
I need this as a png file
png please
I need it as a jpg
can you make that a webp""",
    "lighter file": """make the file smaller
compress this
it's too big to upload, get the size down
get this under 2mb
make it take up less space
reduce the file size
this is 9mb, can you squash it
it won't let me email it, too big
get this under 500kb
squeeze it down, it's too big a file
discord won't take it, make the file smaller
it's 20 meg, get it down
make it small enough to email
smaller file please""",
}

WANTS = {
    "look": """what is this
what's this
what plane is that
what do you think of this
look at this
what aircraft's this
what's wrong here
can you read what this says
what does this say
who's this
where is this
is this the A320 or the A321
describe this picture
what can you see in this
what's going on in this photo
any idea what this error is
rate my landing
rate my outfit
what do you reckon to this
do you like my new chair
check out this sunset
look what I made
is this right
what airport is this
what breed is this dog
how old does this look
is that a crack in the wing
tell me what's in the picture
read the ecam for me
what's that light on the panel
is it blurry or is it just me
why does it look so dark in here
what does the sign say
spot the difference
does this look infected
guess where I am
look at the state of this
thoughts?
opinions on this livery
can you see the runway in this
what's he holding
is this photo any good
what colour would you call that
does this look sharp enough to print
what resolution is this
how big is this picture
what's the size of this image
what settings do you think he used for this photo
is this edited
has this been photoshopped
what do you make of that
can you identify this
what model is it
mine or his, which is better
which of these looks best
solve this
what's the answer to number 4
work out the total on this receipt
translate the sign in this
what does that say in english
is this too much jewellery
look at him bless him
that's my new car
here's my setup
my dinner tonight
took this from the window seat
got this for harry
new wallpaper in the hall
found this in the loft
is that blurry or do I need glasses
sorry about the quality, what do you think that is
it's a bit dark but can you see the gauge
excuse the grain, it was midnight
this is how dark it gets up here
crap photo but look at that view
bit small this but can you make out the numbers
is this good enough for a passport
would this look better in black and white do you think
should I crop this or leave it
is it too bright do you think
how come it's come out so yellow
why's it all pixelated
what's making it go orange like that
which one's sharper, this or the last one
did they edit this
what app do you think he's used
is this 4k
how many megapixels is that
what's the resolution on this
does the colour look right to you
what colour is that, blue or green
who took this
when do you reckon this was taken
how old is this photo do you think
where was this taken
what's happening here then
what am I looking at
what's that in the corner
what's that thing on the left
which one do you prefer
is that supposed to look like that
does that look straight to you
is it on its side or am I going mad
what does the caption mean
can you explain this meme
read that out for me
what's the time on that clock
how many people are in this
is she annoyed in this do you reckon
that's harry's new haircut
our dog in the bath
me on holiday
first flight in the a350
wedding last weekend
new pc is up and running
look at this beauty
this is what I'm dealing with
this just popped up
got this message this morning
is this a scam
what do I press here
what page is this
what's this error
any good?
yes or no
hot or not
score out of ten
be honest
what's missing
can you spot the mistake
guess what this is
how did I do
nailed it
told you it was big
this you?
is that you dave
looks like you this
remind you of anyone""",
    "make": """draw me a cat
draw a picture of a plane
make me a logo
generate an image of a sunset
can you create a picture of dave on a horse
paint me something
design a livery for my virtual airline
make a picture of us all at the pub
I want an image of an A350 on the moon
draw harry
create a logo for my discord server
generate me a wallpaper with mountains
make me an avatar
can you do me a drawing of my dog
design me a poster for the party
picture of a dragon please
do me a cartoon of a pilot
imagine a city made of cheese and draw it
make some art
knock me up a banner for the channel""",
    "cannot": """remove the man in the background
take the car out of this picture
get rid of that bloke behind me
photoshop my ex out
remove the background
cut me out and put me on a beach
put a hat on him
add a plane in the sky
swap our faces
change the sky to a sunset
make me look thinner
put harry in this
make it look like it's snowing
change the colour of the car to red
give me a beard in this
make this a cartoon
turn this into a painting
make him smile
open my eyes in this
remove the watermark
colourise this old black and white photo
add colour to this black and white picture
make this into a video
animate this
make it move
take the wires out of the sky
replace the background with new york
erase the date in the corner
turn me into a pirate
make this look like a pixar character
make the sky blue instead of grey
extend the picture so you can see more of the left
fill in the missing corner
make it look like I'm on a plane
get rid of the red eye
blur just the background
blur his face out
whiten my teeth
remove my spots
get rid of the bin
take the writing off it
get my finger out of the corner of it
can you lose the pylon
remove everyone except me
take my glasses off in this
put sunglasses on the dog
stick a crown on her
give him a big nose
give me muscles
make me taller
make me look younger
make her smile
shut his mouth in this one
make him look the other way
can you make them stand closer together
put me next to the plane
put us on the moon
put it on a white background
cut the plane out so I can use it as a sticker
make the background transparent
get rid of everything behind her
change the background
make the car blue
paint the house white in this
change my hair colour
make my shirt black
make it daytime
turn it into night
make it look like winter
add some snow
put some clouds in
add a rainbow
make the sea bluer but nothing else
only make the sky darker
just brighten her face
blur the faces
pixelate the number plate
hide my address on this letter
blank out the names
get the logo off it
take the date stamp off
rub him out
delete the wire across the top
clear the crowd out of the way
make it look like a drawing
turn it into a sketch
make it anime
do a disney version of us
make this look like van gogh did it
turn my dog into a superhero
swap his head with mine
face swap me and gaz
do an ai version of this
make a video out of this
make the propeller spin
bring this photo to life so he moves
colour in this old photo
what would this look like in colour
colourise it
fill in the bit that's torn
fix the scratch across his face
finish the picture off, the top's missing
make it wider and fill in the sides
zoom out so you can see the rest of it
show me what's behind the door
make another one like this but with a cat
put another plane next to it
write on the shirt that it's his birthday
straighten his teeth
get rid of my double chin
remove the reflection in the window
take the shadow off my face""",
    "discuss": """how does upscaling work
what does enhancing a photo actually do
what's the best app for editing photos
is photoshop worth the money
how do I make a picture brighter on my phone
what's the difference between png and jpg
what does 4k mean
why do photos come out blurry
I sharpened a photo last night and it looked worse
did you see the photo I posted yesterday
I hate having my picture taken
what's better, 1440p or 4k
is 1080p enough for a 27 inch monitor
how do you take a good photo at night
my camera's broken
what's image noise
how do I crop a picture in windows
harry's brilliant at editing pictures
do you think ai pictures are cheating
what's a histogram
who invented photography
why is black and white film more expensive
does upscaling hurt fps
should I turn sharpening on in msfs
what does dlss quality mode do
I need to get better at photography
can a blurry photo ever be fixed properly
what does denoise do in blender
my screen's too bright
turn your brightness down on the monitor then
the sim looks blurry on ultra
my sim looks washed out since the update
how do I flip my screen the right way up
that film was dark
make the font bigger in word how
how do you rotate a video""",
    "able": """can you edit pictures
can you enhance photos
do you do photo editing
are you able to make pictures bigger
can you upscale stuff
could you sharpen a photo if I sent one
if I send you a photo can you fix it
what can you do with pictures
can you draw
can you make images
is there anything you can do with old photos
do you know how to remove backgrounds
can you do 4k
what can you actually do
what are you able to do
what are your features
can you edit videos
are you any good with photos""",
    "act": """remind me at 5 to ring the vet
set an alarm for 7
set a timer for ten minutes
wake me up at six
order me a pizza
book me a taxi for eight
email my boss and say I'm ill
text harry for me
ring my mum
play some music
put some abba on
join the voice chat
come in vc
ban him
kick gaz off the server
mute lewis for ten minutes
delete that message
pin that
make a new channel called flights
change my nickname to skipper
give me the admin role
post that in the other channel
tell everyone in general that we're starting
turn the lights off
turn the heating on
restart the server
shut my pc down
update my drivers for me
open the garage door
buy me those trainers
put it in my calendar
add milk to my shopping list
start a poll about friday
invite tess to the server
message sam and tell him I'm late
download msfs for me
install the update
check my emails
log in to my account
pay my gas bill
start the minecraft server
send this to harry
print this
save this to my computer
make a spreadsheet of that and send it
call me a cab
record this
stream it for us
react with a thumbs up to that
move us all to the lobby
ban gaz
ban that bloke
kick tess
kick him out
boot him off the server
mute them both
time him out for an hour
unban my mate
delete his last message
clear the chat
lock this channel
rename the channel to flights
make me an admin
give sam the pilot role
change the server icon
change my name to bigfoot
remind me tomorrow to put the bins out
remind me in an hour
remind us all on friday
give me a shout at half past
ping me when it's done
let me know when it stops raining
wake me at 7
start a countdown
email the school for me
send my nan a card
send harry the link
text my mum I'm late
phone the garage and book it in
order some milk
order us a takeaway
book a table for four
book me a flight to malaga
buy it for me
pay that for me
transfer him a tenner
put the kettle on for me with that smart plug
turn my pc off
turn the telly over
switch the lights on in the lounge
lock the front door
start the car
restart the bot
update windows for me
install discord on my phone
fix my computer remotely
open spotify
play despacito
skip this song
turn the music up
join us in voice
stream your screen
record the call
take a screenshot of my desktop
save that to my drive
upload that to youtube
post this on facebook
tweet that
add it to the calendar
put a reminder in for monday
do my shopping
print that out for me""",
}

# Everything else: talk, and things he does by talking. These are here so that they're not taken for any of the above.
TALK = """what's the capital of peru
how do I reset an altimeter
morning dave
I'm knackered
tell me a joke
what's the weather at EGCC
translate this into french
what does that mean
remember that I'm allergic to nuts
how much is 40 miles in km
my landing was awful
make it shorter
say that again but simpler
explain it like I'm five
give me a recipe for chilli
write me a poem about gravy
write a message to my landlord about the boiler
summarise this for me
what's the checklist for engine start
make up a story about a pigeon
turn it off and on again you reckon
sort my life out
make me a brew
give us a kiss
get the kettle on
fix my marriage
put a smile on my face
roast gaz
make him jealous
help me fix my pc
sort this error out
give me some ideas for tea
do my homework
do the maths for me
make it make sense
fetch us a beer
bring me a bacon butty
work out the fuel for me
convert this to feet
decode this
what's harry up to
tell sam he's a muppet
say hello to tess
wish lewis happy birthday
make a list of things to pack
plan me a route to malaga
look up who won last night
check the metar for heathrow
find out when the next eclipse is
send help
kill me now
shoot me
wake me up when it's over
turn it in
clean your room
brighten up mate
lighten up
you're looking sharp today
that's a bit dark
he's not very bright
crop tops are back in
I need to get in better shape
my eyes have gone blurry I'm that tired
it's freezing in here
warm me up""".split("\n")

STEPS, WANTS = ({k: v.split("\n") for k, v in d.items()} for d in (STEPS, WANTS))


def rows():
    """[(what they said, what sort of job)], for the first question."""
    return [*((t, "change") for ts in STEPS.values() for t in ts), *((t, k) for k, ts in WANTS.items() for t in ts), *((t, "talk") for t in TALK)]
